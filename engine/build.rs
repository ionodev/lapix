//! Python's library is there without its development files on many computers. The linker wants its short name, so it gets a link.
fn main() {
    println!("cargo:rerun-if-changed=build.rs");
    if std::env::var("CARGO_CFG_TARGET_OS").as_deref() != Ok("linux") {
        return;
    }
    let ask = "import sysconfig, os; v = sysconfig.get_config_vars(); print(v['VERSION']); print(os.path.join(v['LIBDIR'], v.get('MULTIARCH') or '')); print(v['LIBDIR'])";
    let python = std::env::var("PYO3_PYTHON").unwrap_or("python3".into());
    let Ok(said) = std::process::Command::new(python).args(["-c", ask]).output() else { return };
    let said = String::from_utf8_lossy(&said.stdout).into_owned();
    let mut lines = said.lines();
    let Some(version) = lines.next() else { return };
    let out = std::env::var("OUT_DIR").unwrap();
    for folder in lines {
        let real = format!("{folder}/libpython{version}.so.1.0");
        if std::path::Path::new(&real).exists() {
            let link = format!("{out}/libpython{version}.so");
            let _ = std::fs::remove_file(&link);
            #[cfg(unix)]
            std::os::unix::fs::symlink(&real, &link).unwrap();
            println!("cargo:rustc-link-search=native={out}");
            break;
        }
    }
    // A finished game brings its own Python along
    println!("cargo:rustc-link-arg-bins=-Wl,-rpath,$ORIGIN/python");
}
