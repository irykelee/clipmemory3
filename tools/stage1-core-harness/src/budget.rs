//! **搜索 P95 预算判据**（纯函数 ⇒ 可脱离 harness 单测）。
//!
//! ⚠️ **为什么要有这个模块**（2026-11-17 独立核验 H-1）：
//!   原来 `p95` 只出现在**字段名**与 JSON 输出里 ⇒ **没有任何比较 / 断言**
//!   ⇒ 把 `SearchIndex::search` 人为拖慢 100 ms/次后，`cargo test` 0 红、
//!   harness `exit 0`，实测 `substring_p95 ≈ 110 ms` / `prefix_p95 ≈ 115 ms`
//!   —— **超总纲 §11 的 ≤ 50 ms 预算 2.2 倍仍然「通过」**
//!   ⇒ 预算写在文档里，但**没有机器在守它**。
//!
//! ⚠️ **本模块只做判定，不做测量** —— 测量在 harness 的主流程里，
//!   判定在这里 ⇒ 两者**解耦** ⇒ 单元测试可以直接喂「超预算的样本」
//!   （不需要跑 10K 语料、不需要计时器）⇒ 判据被弱化时测试**当场变红**。

/// 总纲 §11 的搜索 P95 预算（**毫秒**）—— 默认值，**不可默认绕过**。
///
/// ⚠️ 这是**预算**，不是「实测值」⇒ 它是契约的一部分（写死在这里 + 文档引用）。
pub const DEFAULT_MAX_SEARCH_P95_MS: f64 = 50.0;

/// 一次运行的两个搜索 P95（**子串** / **前缀**）。
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct SearchP95Sample {
    pub substring_p95_ms: f64,
    pub prefix_p95_ms: f64,
}

/// 一条预算违规（**超出多少**也在里面 ⇒ stderr 能说清差多少）。
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct SearchP95Violation {
    /// 指标名（`substring` / `prefix`）—— **固定** ⇒ 可逐行比对。
    pub metric: &'static str,
    /// 实测 P95（毫秒）。
    pub actual_ms: f64,
    /// 预算（毫秒）。
    pub budget_ms: f64,
}

impl SearchP95Violation {
    /// 超出预算多少（毫秒；恒 ≥ 0）。
    pub fn excess_ms(&self) -> f64 {
        self.actual_ms - self.budget_ms
    }
}

/// 判定「两个搜索 P95 是否都在预算内」。
///
/// ⚠️ **两个指标都要判** —— 只判一个 ⇒ 另一个可以悄悄退化
///   （前缀搜索本来就是更贵的那条，见文档 §3.3）。
///
/// ⚠️ **边界含等号** —— `actual == budget` ⇒ **不算违规**（预算就是上限）。
///
/// ⚠️ **返回空 vec = 通过** —— 调用方据此决定退出码
///   ⇒ 判定本身**纯**、无副作用、可单测。
pub fn check_search_p95(sample: &SearchP95Sample, budget_ms: f64) -> Vec<SearchP95Violation> {
    let mut violations = Vec::new();
    for (metric, actual_ms) in [
        ("substring", sample.substring_p95_ms),
        ("prefix", sample.prefix_p95_ms),
    ] {
        if actual_ms > budget_ms {
            violations.push(SearchP95Violation {
                metric,
                actual_ms,
                budget_ms,
            });
        }
    }
    violations
}

#[cfg(test)]
mod tests {
    use super::*;

    fn sample(substring: f64, prefix: f64) -> SearchP95Sample {
        SearchP95Sample {
            substring_p95_ms: substring,
            prefix_p95_ms: prefix,
        }
    }

    #[test]
    fn within_budget_passes() {
        let s = sample(0.3, 2.2);
        assert!(check_search_p95(&s, DEFAULT_MAX_SEARCH_P95_MS).is_empty());
    }

    #[test]
    fn exactly_at_budget_passes() {
        // 预算是**上限** ⇒ 等于预算不算超。
        let s = sample(50.0, 50.0);
        assert!(check_search_p95(&s, DEFAULT_MAX_SEARCH_P95_MS).is_empty());
    }

    #[test]
    fn substring_over_budget_fails_and_reports_excess() {
        let s = sample(110.76, 2.0);
        let v = check_search_p95(&s, DEFAULT_MAX_SEARCH_P95_MS);
        assert_eq!(v.len(), 1, "只该报子串一条：{v:?}");
        assert_eq!(v[0].metric, "substring");
        assert!((v[0].actual_ms - 110.76).abs() < 1e-9);
        assert!((v[0].budget_ms - 50.0).abs() < 1e-9);
        // ⚠️ **必须说清「超出多少」** —— 否则 stderr 只会说「超预算」，
        //   看不出严重程度（审计 H-1 的验收项）。
        assert!(
            (v[0].excess_ms() - 60.76).abs() < 1e-9,
            "超出量必须可复算：{:?}",
            v[0].excess_ms()
        );
    }

    #[test]
    fn prefix_over_budget_fails_independently() {
        // ⚠️ **前缀是独立的一条** —— 只判子串的话这条能悄悄退化。
        let s = sample(0.3, 115.74);
        let v = check_search_p95(&s, DEFAULT_MAX_SEARCH_P95_MS);
        assert_eq!(v.len(), 1, "只该报前缀一条：{v:?}");
        assert_eq!(v[0].metric, "prefix");
        assert!((v[0].excess_ms() - 65.74).abs() < 1e-9);
    }

    #[test]
    fn both_over_budget_reports_both() {
        let s = sample(110.76, 115.74);
        let v = check_search_p95(&s, DEFAULT_MAX_SEARCH_P95_MS);
        assert_eq!(v.len(), 2, "两条都要报：{v:?}");
        assert_eq!(v[0].metric, "substring");
        assert_eq!(v[1].metric, "prefix");
    }

    #[test]
    fn zero_budget_rejects_every_positive_p95() {
        // 审计的验收手法：`--max-search-p95-ms 0` ⇒ 必须失败并说明超出多少。
        let s = sample(0.0001, 0.0001);
        let v = check_search_p95(&s, 0.0);
        assert_eq!(v.len(), 2, "{v:?}");
        for violation in &v {
            assert!(violation.excess_ms() > 0.0);
        }
    }

    #[test]
    fn explicit_larger_budget_is_respected_but_not_default() {
        // ⚠️ 「预算可配置」≠「预算可以默认绕过」——
        //   默认值必须**就是**总纲 §11 的 50 ms。
        assert_eq!(DEFAULT_MAX_SEARCH_P95_MS, 50.0);
        // 显式放大后，同一个样本就**不再**违规（这是配置的能力，不是漏洞）。
        let s = sample(110.76, 115.74);
        assert!(!check_search_p95(&s, DEFAULT_MAX_SEARCH_P95_MS).is_empty());
        assert!(check_search_p95(&s, 500.0).is_empty());
    }
}
