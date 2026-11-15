//! 架构守卫（总纲 §4.2 规则 1 / G4-6）：core **不得**依赖任何 OS / UI / 剪贴板 crate。
//!
//! 这条规则原先只写在散文里 ⇒ 靠人记。本次把它变成机器判据：
//! 任何往 core/Cargo.toml 加依赖的改动，都必须先改这条守卫并说明理由。

use std::path::Path;

fn repo_root() -> std::path::PathBuf {
    // core/ 的上一级 = workspace 根。
    Path::new(env!("CARGO_MANIFEST_DIR"))
        .parent()
        .expect("core/ 必须在 workspace 根下")
        .to_path_buf()
}

#[test]
fn core_has_no_dependencies() {
    let manifest = Path::new(env!("CARGO_MANIFEST_DIR")).join("Cargo.toml");
    let text = std::fs::read_to_string(&manifest).expect("读取 core/Cargo.toml");

    // 去掉注释后再找依赖表，避免注释里的示例被误判。
    let code: String = text
        .lines()
        .filter(|l| !l.trim_start().starts_with('#'))
        .collect::<Vec<_>>()
        .join("\n");

    let mut in_deps = false;
    let mut deps: Vec<String> = Vec::new();
    for line in code.lines() {
        let trimmed = line.trim();
        if trimmed.starts_with('[') {
            in_deps = trimmed == "[dependencies]";
            continue;
        }
        if in_deps && !trimmed.is_empty() {
            deps.push(trimmed.to_string());
        }
    }

    assert!(
        deps.is_empty(),
        "core/Cargo.toml 出现了依赖 {:?} —— core 必须保持平台无关（总纲 §4.2 规则 1）。\
         若确有必要，先在本文件里登记理由与豁免范围。",
        deps
    );
}

#[test]
fn platform_layers_do_not_redefine_core_types() {
    //! 「core 是唯一事实源」必须机器可判，否则「三平台同构」只是口头约定。
    //!
    //! 判据：`platform/*/src/*.rs` 里不得出现 `Capture` / `ContentKind` / `PortError`
    //! / `ProbeReport` / `ClipboardPort` 的**定义**（`use core::…` 的导入不算定义）。
    //!
    //! ⚠️ 可见性**不限 `pub`**：私有 `struct Capture` 同样是在重定义 core 的类型
    //! （会让 core 与 platform 各有一份互不相干的同名类型）。
    //! ⇒ 匹配 `struct` / `enum` / `trait` 关键字 + 类型名，**不要求** `pub` 前缀。

    let root = repo_root();
    let forbidden = [
        "struct Capture",
        "enum ContentKind",
        "struct PortError",
        "struct ProbeReport",
        "trait ClipboardPort",
    ];

    let mut violations: Vec<String> = Vec::new();

    for platform in ["common", "macos", "windows", "linux"] {
        let dir = root.join("platform").join(platform).join("src");
        let Ok(entries) = std::fs::read_dir(&dir) else {
            continue; // 该平台尚未创建 ⇒ 无违规
        };
        for entry in entries.flatten() {
            let path = entry.path();
            if path.extension().and_then(|e| e.to_str()) != Some("rs") {
                continue;
            }
            let Ok(text) = std::fs::read_to_string(&path) else {
                continue;
            };
            for (i, line) in text.lines().enumerate() {
                let t = line.trim();
                // 注释行不算定义
                if t.starts_with("//") {
                    continue;
                }
                for f in forbidden {
                    if t.starts_with(f) {
                        violations.push(format!(
                            "{}:{} 定义了 {} —— 类型必须来自 core",
                            path.display(),
                            i + 1,
                            f
                        ));
                    }
                }
            }
        }
    }

    assert!(
        violations.is_empty(),
        "platform 层重新定义了 core 的类型：\n{}\n\
         ⇒ core 会退化成死代码，平台差异将无法被编译器发现。",
        violations.join("\n")
    );
}

#[test]
fn platform_layers_depend_on_core() {
    //! 每个平台适配器都必须**依赖** core —— 否则它与 core 无关，
    //! 「三平台同构」无从谈起（这条守卫抓的是「忘了加依赖」而非「用错了类型」）。

    let root = repo_root();
    let mut missing: Vec<String> = Vec::new();

    for platform in ["common", "macos", "windows", "linux"] {
        let manifest = root.join("platform").join(platform).join("Cargo.toml");
        let Ok(text) = std::fs::read_to_string(&manifest) else {
            continue;
        };
        if !text.contains("core = { workspace = true }") {
            missing.push(format!("platform/{}", platform));
        }
    }

    assert!(
        missing.is_empty(),
        "以下 platform crate 没有依赖 core：{:?} —— core 必须被真正使用，而不是空转。",
        missing
    );
}
