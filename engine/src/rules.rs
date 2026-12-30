//! The rules of a game, in Python. engine/python/rules.py is the `lapix` module that they use, and it asks World::access().
use crate::world::{Value, World};
use std::cell::RefCell;

thread_local! {
    /// The world while a game runs. Python asks it in the middle of a tick, so nobody else may hold it then
    static WORLD: RefCell<Option<World>> = const { RefCell::new(None) };
}

pub fn give(world: World) { WORLD.with(|w| *w.borrow_mut() = Some(world)) }
pub fn with<T>(f: impl FnOnce(&mut World) -> T) -> T { WORLD.with(|w| f(w.borrow_mut().as_mut().expect("the world is there"))) }

/// Everything that runs inside the game's Python: the `lapix` module, and what the engine adds to it
pub const LIBRARY: &str = concat!(include_str!("../python/rules.py"), "\n",
    include_str!("../python/host.py"),
    include_str!("../python/saves.py"), include_str!("../python/pads.py"), "\n", include_str!("../python/fast.py"), "\n", include_str!("../python/levels.py"), "\n", include_str!("../python/moments.py"), "\n", include_str!("../python/controls.py"), "\n", include_str!("../python/behind.py"), "\n", include_str!("../python/movements.py"), "\n", include_str!("../python/more.py"), "\n", include_str!("../python/computer.py"), "\n", include_str!("../python/looks.py"));

pub trait Rules {
    fn tick(&mut self);
    /// The value of a piece of Python as JSON: {"value": its text} or {"problem": what went wrong}
    fn ask(&mut self, _code: &str) -> String { String::new() }
    /// The rules or the world were changed while the game runs, see live.rs and python/live.py
    fn live(&mut self, _what: &str, _with: &str) -> String { String::new() }
    /// Which functions ran since the last time, for the debugger, as JSON
    fn report(&mut self, _logging: bool) -> String { String::new() }
}

#[cfg(not(target_arch = "wasm32"))]
pub mod desktop {
    use super::*;
    use pyo3::prelude::*;
    use pyo3::types::{PyDict, PyFloat, PyInt, PyString, PyTuple};
    use std::ffi::CString;

    fn from(value: &Bound<PyAny>) -> Value {
        if let Ok(text) = value.cast::<PyString>() {
            Value::Text(text.to_string_lossy().into_owned())
        } else if value.is_instance_of::<PyInt>() {
            value.extract().map_or(Value::Nothing, Value::Int)
        } else if value.is_instance_of::<PyFloat>() {
            value.extract().map_or(Value::Nothing, Value::Float)
        } else {
            Value::Nothing
        }
    }

    /// _access(iid, what, ...)
    #[pyfunction]
    #[pyo3(signature = (*args))]
    fn _access(py: Python, args: &Bound<PyTuple>) -> PyResult<Py<PyAny>> {
        let values: Vec<Value> = args.iter().map(|a| from(&a)).collect();
        Ok(match with(|world| world.access(&values)) {
            Value::Nothing => "\0".into_pyobject(py)?.into_any().unbind(),
            Value::Int(v) => v.into_pyobject(py)?.into_any().unbind(),
            Value::Float(v) => v.into_pyobject(py)?.into_any().unbind(),
            Value::Text(v) => v.into_pyobject(py)?.into_any().unbind(),
        })
    }

    /// Python on Windows reads its own copy of these, which only the C library can change
    fn set(name: &str, value: impl AsRef<std::ffi::OsStr>) {
        std::env::set_var(name, &value);
        #[cfg(windows)]
        {
            use std::os::windows::ffi::OsStrExt;
            extern "C" { fn _wputenv_s(name: *const u16, value: *const u16) -> i32; }
            let wide = |text: &std::ffi::OsStr| text.encode_wide().chain([0]).collect::<Vec<u16>>();
            unsafe { _wputenv_s(wide(name.as_ref()).as_ptr(), wide(value.as_ref()).as_ptr()); }
        }
    }

    pub struct Python3 {
        dispatch: Py<PyAny>,
        iid: i64,
    }

    impl Python3 {
        pub fn start(code: &str) -> Result<Python3, String> {
            // A finished game has its own Python beside it, with everything in one .zip file, and uses nothing of the computer's
            let own = std::env::current_exe().ok().and_then(|p| p.parent().map(|p| p.join("python")));
            let zip = own.as_ref().and_then(|own| std::fs::read_dir(own).ok()).and_then(|mut all| {
                all.find_map(|one| one.ok().filter(|one| matches!(one.file_name().to_str(), Some(name) if name.starts_with("python3") && name.ends_with(".zip"))).map(|one| one.path()))
            });
            if let (Some(own), Some(zip)) = (own, zip) {
                set("PYTHONHOME", &own);
                set("PYTHONPATH", std::env::join_paths([zip, own]).unwrap_or_default());
                set("PYTHONNOUSERSITE", "1");
            }
            set("PYTHONDONTWRITEBYTECODE", "1");
            if let Some(saves) = std::env::var_os("LAPIX_SAVES") { set("LAPIX_SAVES", saves) }
            Python::initialize();
            Python::attach(|py| {
                let names = PyDict::new(py);
                names.set_item("__name__", "_lapix_rules")?;
                names.set_item("__builtins__", py.import("builtins")?)?;
                let access = wrap_pyfunction!(_access, py)?;
                names.set_item("_access", access)?;
                // _host(iid, kind, name): kind 3 is an error in the rules
                let host = c"def _host(iid, kind, name):\n    if kind == 3:\n        import os\n        os.write(2, (trace_text(iid).replace('\\r\\n', '\\n') + '\\n').encode('utf-8', 'replace'))\n";
                let library = CString::new(LIBRARY).expect("the library has no zeros");
                py.run(&library, Some(&names), Some(&names))?;
                py.run(host, Some(&names), Some(&names))?;
                if std::env::var_os("LAPIX_LIVE").is_some() {
                    py.run(&CString::new(include_str!("../python/live.py")).expect("no zeros"), Some(&names), Some(&names))?;
                }
                let dispatch = names.get_item("_dispatch")?.expect("the library has _dispatch");
                let iid: i64 = dispatch.call1(("new",))?.extract()?;
                dispatch.call1(("start", iid, code))?;
                Ok(Python3 { dispatch: dispatch.unbind(), iid })
            })
            .map_err(|problem: PyErr| Python::attach(|py| { problem.print(py); format!("Python started but could not be set up: {problem}") }))
        }
    }

    impl Rules for Python3 {
        fn tick(&mut self) {
            Python::attach(|py| {
                if let Err(problem) = self.dispatch.bind(py).call1(("tick", self.iid)) {
                    problem.print(py);
                }
            });
        }

        fn ask(&mut self, code: &str) -> String {
            Python::attach(|py| self.dispatch.bind(py).call1(("debug_ask", self.iid, code)).and_then(|a| a.extract()).unwrap_or_else(|p| { p.print(py); String::new() }))
        }

        fn live(&mut self, what: &str, with: &str) -> String {
            Python::attach(|py| self.dispatch.bind(py).call1((format!("live_{what}"), self.iid, with)).and_then(|a| a.extract()).unwrap_or_else(|p| { p.print(py); "it couldn't be changed in place".into() }))
        }

        fn report(&mut self, logging: bool) -> String {
            Python::attach(|py| self.dispatch.bind(py).call1(("debug_report", self.iid, "", logging)).and_then(|a| a.extract()).unwrap_or_else(|p| { p.print(py); String::new() }))
        }
    }
}
