//! Python's library is there without its development files on many computers. The linker wants its short name, so it gets a link.
fn main() {
    println!("cargo:rerun-if-changed=build.rs");
    println!("cargo:rerun-if-env-changed=PYO3_PYTHON");
    let system = std::env::var("CARGO_CFG_TARGET_OS").unwrap_or_default();
    if system == "macos" {
        println!("cargo:rustc-link-arg-bins=-Wl,-rpath,@executable_path/python");
    }
    if system != "linux" && system != "macos" {
        return;
    }
    let ask = "import sysconfig, sys, os; v = sysconfig.get_config_vars(); print(v['VERSION']); print(os.path.join(v['LIBDIR'], v.get('MULTIARCH') or '')); print(v['LIBDIR']); print(os.path.join(sys.base_prefix, 'lib'))";
    let python = std::env::var("PYO3_PYTHON").unwrap_or("python3".into());
    let Ok(said) = std::process::Command::new(python).args(["-c", ask]).output() else { return };
    let said = String::from_utf8_lossy(&said.stdout).into_owned();
    let mut lines = said.lines();
    let Some(version) = lines.next() else { return };
    let out = std::env::var("OUT_DIR").unwrap();
    if system == "macos" {
        for folder in lines { println!("cargo:rustc-link-search=native={folder}") }
        return;
    }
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
    // See tools/package.py: this computer's sound library may need a newer glibc than the program shall
    println!("cargo:rerun-if-env-changed=LAPIX_PORTABLE");
    if std::env::var("LAPIX_PORTABLE").is_ok() {
        println!("cargo:rustc-link-arg-bins=-Wl,--allow-shlib-undefined");
    }
    // A finished game brings its own Python along
    println!("cargo:rustc-link-arg-bins=-Wl,-rpath,$ORIGIN/python");
}
