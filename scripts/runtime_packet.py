"""运行态证据包 schema 原语：字段、覆盖矩阵与文本质量检查。"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any, Protocol

from managed_assets import fingerprint

RUNTIME_PACKET_SCHEMA = "docs-harness/runtime-verification/v1"
ACCEPTANCE_ASSET_SCHEMA_VERSION = "docs-harness/acceptance-asset/v1"
RUNTIME_PACKET_EXAMPLE = """快速生成骨架（推荐，字段由 schema 常量自动派生）：
  python3 scripts/harness.py runtime init --target . --task <task> \\
    --surface <web_ui|desktop_ui|mobile_ui|api|cli|install|other> \\
    --risk <simple|complex> [--mock] [--acceptance-ref <path>] [--force]

运行态证据包形状（docs-harness/runtime-verification/v1）：
{
  "schema_version": "docs-harness/runtime-verification/v1",
  "task": "<证据包目录名>",
  "surface": "web_ui|desktop_ui|mobile_ui|api|cli|install|other",
  "risk": "simple|complex",
  "acceptance_ref": "docs/acceptance/<任务>.json（可选；关联 live_e2e 验收时必填）",
  "environment": {
    "description": "<系统/运行时/设备，>=20字>",
    "start_command": "<启动命令，>=10字>",
    "data_setup": "<测试数据准备，>=10字>",
    "mock": false,
    "mock_rationale": "<仅 mock=true 时必填>=20字；mock=false 时省略或 null>",
    "mock_limitations": "<仅 mock=true 时必填>=20字；mock=false 时省略或 null>"
  },
  "flows": [{"name": "<流程>", "criterion_id": "c1（可选；live_e2e 必填）", "steps": ["<步骤1>", "<步骤2>"], "expected": "<预期>", "observed": "<实际观察，不可照抄 expected>", "evidence_refs": ["evidence/<文件>"]}],
  "states": [{"name": "success", "applicable": true, "expected": "<预期>", "observed": "<实际观察>", "evidence_refs": ["evidence/<文件>"], "reason": null}],
  "data": [{"scenario": "realistic", "input": "<输入>", "expected": "<预期>", "observed": "<实际观察>", "evidence_refs": ["evidence/<文件>"]}],
  "ui": {
    "applicable": true,
    "reason": null,
    "viewports": [
      {"name": "default-light", "size": "411x914", "theme": "light", "evidence_refs": ["evidence/light.png"]},
      {"name": "narrow-light", "size": "320x914", "theme": "light", "evidence_refs": ["evidence/narrow.png"]}
    ],
    "visual_checks": {"hierarchy": "<>=12字>", "spacing": "<>=12字>", "contrast": "<>=12字>", "responsive": "<>=12字>"},
    "interaction_checks": {"feedback": "<>=12字>", "loading": "<>=12字>", "keyboard": "<>=12字>", "error_recovery": "<>=12字>"},
    "copy_checks": {"terminology": "<>=12字>", "error_messages": "<>=12字>", "next_action": "<>=12字>", "no_internal_terms": "<>=12字>"},
    "accessibility_checks": {"focus_visible": "<>=12字>", "labels": "<>=12字>", "contrast": "<>=12字>", "keyboard_navigation": "<>=12字>"},
    "evidence_refs": ["evidence/light.png", "evidence/narrow.png"],
    "visual_review": {
      "reviewer": "product_visual_director_subagent|fallback_self",
      "verdict": "approved|changes_requested",
      "reviewed_screenshots": ["evidence/light.png", "evidence/narrow.png"],
      "findings": ["<六维评审具体发现或肯定依据，>=12字>"],
      "fallback_reason": "<仅 fallback_self 必填>=12字>"
    }
  },
  "probes": [{"name": "<探测>", "intent": "edge|invalid|permission|recovery|data|abuse", "result": "<实际结果>", "evidence_refs": ["evidence/<文件>"]}],
  "defects": [{"summary": "<缺陷>=12字>", "severity": "blocker|major|minor", "fix": "<修复>=12字>", "recheck": "<复验>=12字>", "evidence_refs": ["evidence/<文件>"]}],
  "no_defect_rationale": null,
  "iterations": [{"pass": 1, "status": "passed|failed", "deploy_ref": "<构建标识，live_e2e 必填>", "rechecked_criteria": ["c1（修复后终轮必填）"], "summary": "<本轮走查>", "evidence_refs": ["evidence/<文件>"]}],
  "uncovered": [],
  "conclusion": "<运行态结论，>=20字>"
}
路径与分级：
- A/B 级复杂、核心交互改版或 live_e2e 放 docs/runtime-verification/<task>/packet.json（risk=complex，入库）；UI 须提供 ui.viewports（>=2 个不同尺寸，满足 >=2 不同尺寸时可用可选 theme=light|dark 拆分同尺寸明暗主题）、4 组 ui.*_checks 与双桶对抗探测；关联 acceptance_ref 时必填 ui.visual_review 且终态为 approved（最多 2-3 轮）。
- 非 UI 小改动与 C 级局部 UI 微调（单组件/单弹窗样式、对齐、文案或状态行调整，无 acceptance_ref）放 .docs-harness/runtime/<task>/packet.json（risk=simple，不入库）；C 级 UI 轻量门槛：>=1 流程、>=1 视口截图、visual_checks+copy_checks、success+error 状态、realistic+empty 数据、>=1 对抗探测。
关键互斥约束：
- 非 UI 任务 ui 设为 {"applicable": false, "reason": "<>=12字>"}；states 中 applicable=false 时须显式保留 expected: null, observed: null, evidence_refs: [] 并填 reason。
- defects 与 no_defect_rationale 互斥：有 defects 时 no_defect_rationale 必须为 null 且 iterations 保留失败轮与修复后终轮 passed；无 defects 时 no_defect_rationale 必填 >=30 字且 iterations 不含 failed。
- iterations[].status 仅接受 passed|failed；defects[].severity 仅接受 blocker|major|minor。
- 关联带 live_e2e 的 Acceptance 时额外硬校验：environment.mock=false、冻结实机 criterion_id 100% 覆盖、每轮 deploy_ref、缺陷修复后终轮变更 deploy_ref 并填 rechecked_criteria。
检查器拒绝空泛观察、缺失证据、必需状态/数据场景缺失、UI 单视口或重复截图、未通过或未读真图的视觉总监审查、无对抗探测、缺陷未闭环、未声明的 mock 限制。"""
SURFACES = ("web_ui", "desktop_ui", "mobile_ui", "api", "cli", "install", "other")
RISK_LEVELS = ("simple", "complex")
SEVERITIES = ("blocker", "major", "minor")
PROBE_INTENTS = ("edge", "invalid", "permission", "recovery", "data", "abuse")
UI_SURFACES = ("web_ui", "desktop_ui", "mobile_ui")
TASK_PATTERN = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
VIEWPORT_PATTERN = re.compile(r"^\d{3,5}x\d{3,5}$")
GENERIC_TEXTS = {
    "正常", "通过", "无问题", "无异常", "一切正常", "符合预期", "已验证", "已走查",
    "已经验证", "没有问题", "ok", "okay", "pass", "passed", "none", "good", "done",
    "n/a", "na", "success",
}
TOP_LEVEL_FIELDS = (
    "schema_version", "task", "surface", "risk", "environment", "flows", "states",
    "data", "ui", "probes", "defects", "no_defect_rationale", "iterations",
    "uncovered", "conclusion",
)
OPTIONAL_TOP_LEVEL_FIELDS = ("acceptance_ref",)
ALLOWED_TOP_LEVEL_FIELDS = TOP_LEVEL_FIELDS + OPTIONAL_TOP_LEVEL_FIELDS
ENVIRONMENT_FIELDS = (
    "description", "start_command", "data_setup", "mock", "mock_rationale",
    "mock_limitations",
)
FLOW_FIELDS = ("name", "steps", "expected", "observed", "evidence_refs")
FLOW_OPTIONAL_FIELDS = ("criterion_id",)
ALLOWED_FLOW_FIELDS = FLOW_FIELDS + FLOW_OPTIONAL_FIELDS
STATE_FIELDS = ("name", "applicable", "expected", "observed", "evidence_refs", "reason")
DATA_FIELDS = ("scenario", "input", "expected", "observed", "evidence_refs")
UI_FIELDS = (
    "applicable", "reason", "viewports", "visual_checks", "interaction_checks",
    "copy_checks", "accessibility_checks", "evidence_refs",
)
SIMPLE_UI_FIELDS = (
    "applicable", "reason", "viewports", "visual_checks", "copy_checks",
    "evidence_refs",
)
SIMPLE_UI_CHECK_GROUPS = ("visual_checks", "copy_checks")
UI_OPTIONAL_FIELDS = ("visual_review",)
ALLOWED_UI_FIELDS = UI_FIELDS + UI_OPTIONAL_FIELDS
VISUAL_REVIEW_FIELDS = ("reviewer", "verdict", "reviewed_screenshots", "findings", "fallback_reason")
VISUAL_REVIEW_REQUIRED_FIELDS = ("reviewer", "verdict", "reviewed_screenshots", "findings")
VISUAL_REVIEWERS = ("product_visual_director_subagent", "fallback_self")
VISUAL_REVIEW_VERDICTS = ("approved", "changes_requested")
VISUAL_REVIEW_MAX_ROUNDS = 3
VIEWPORT_FIELDS = ("name", "size", "evidence_refs")
VIEWPORT_OPTIONAL_FIELDS = ("theme",)
ALLOWED_VIEWPORT_FIELDS = VIEWPORT_FIELDS + VIEWPORT_OPTIONAL_FIELDS
VIEWPORT_THEMES = ("light", "dark")
PROBE_FIELDS = ("name", "intent", "result", "evidence_refs")
DEFECT_FIELDS = ("summary", "severity", "fix", "recheck", "evidence_refs")
ITERATION_FIELDS = ("pass", "status", "summary", "evidence_refs")
ITERATION_OPTIONAL_FIELDS = ("deploy_ref", "rechecked_criteria")
ALLOWED_ITERATION_FIELDS = ITERATION_FIELDS + ITERATION_OPTIONAL_FIELDS
LIVE_E2E_FIELDS = (
    "real_dependencies", "environment", "isolation_and_cleanup", "deploy_command",
    "max_fix_rounds", "confirm_before_run",
)
LIVE_E2E_REQUIRED_FIELDS = (
    "real_dependencies", "environment", "isolation_and_cleanup", "deploy_command",
)
LIVE_E2E_EVIDENCE_LAYERS = ("local_runtime", "real_device")
LIVE_E2E_DEFAULT_MAX_FIX_ROUNDS = 3
LIVE_E2E_MIN_FIX_ROUNDS = 1
LIVE_E2E_MAX_FIX_ROUNDS = 10
LIVE_E2E_CONFIRM_DEFAULT = True
UI_CHECK_KEYS = {
    "visual_checks": ("hierarchy", "spacing", "contrast", "responsive"),
    "interaction_checks": ("feedback", "loading", "keyboard", "error_recovery"),
    "copy_checks": ("terminology", "error_messages", "next_action", "no_internal_terms"),
    "accessibility_checks": ("focus_visible", "labels", "contrast", "keyboard_navigation"),
}
_UI_REQUIRED_STATES = (("success",), ("empty",), ("error",), ("loading", "disabled", "permission", "offline"))
_UI_REQUIRED_DATA = (("realistic",), ("empty",), ("invalid",), ("long", "special"))
SIMPLE_UI_REQUIRED_STATES = (("success",), ("error",))
SIMPLE_UI_REQUIRED_DATA = (("realistic",), ("empty",))
REQUIRED_STATES = {
    "web_ui": _UI_REQUIRED_STATES,
    "desktop_ui": _UI_REQUIRED_STATES,
    "mobile_ui": _UI_REQUIRED_STATES,
    "api": (("success",), ("validation_error",), ("auth_error",), ("not_found", "conflict", "rate_limit")),
    "cli": (("success",), ("invalid_input",), ("runtime_error",)),
    "install": (("fresh_install",), ("upgrade",), ("failure",), ("uninstall", "rollback")),
    "other": (("success",), ("error",), ("edge",)),
}
REQUIRED_DATA = {
    "web_ui": _UI_REQUIRED_DATA,
    "desktop_ui": _UI_REQUIRED_DATA,
    "mobile_ui": _UI_REQUIRED_DATA,
    "api": (("realistic",), ("empty",), ("invalid",), ("boundary",)),
    "cli": (("realistic",), ("empty",), ("invalid",), ("boundary",)),
    "install": (("fresh",), ("upgrade",), ("failure",), ("rollback",)),
    "other": (("realistic",), ("empty",), ("invalid",)),
}


def is_simple_ui(surface: Any, risk: Any) -> bool:
    return surface in UI_SURFACES and risk == "simple"


def required_states_for(surface: Any, risk: Any) -> tuple[tuple[str, ...], ...]:
    return SIMPLE_UI_REQUIRED_STATES if is_simple_ui(surface, risk) else REQUIRED_STATES.get(surface, ())


def required_data_for(surface: Any, risk: Any) -> tuple[tuple[str, ...], ...]:
    return SIMPLE_UI_REQUIRED_DATA if is_simple_ui(surface, risk) else REQUIRED_DATA.get(surface, ())


def ui_check_groups_for(risk: Any) -> tuple[str, ...]:
    return SIMPLE_UI_CHECK_GROUPS if risk == "simple" else tuple(UI_CHECK_KEYS)


class PacketContext(Protocol):
    packet: dict[str, Any]
    stats: dict[str, int]

    def error(self, code: str, message: str, path: str | None = None) -> None: ...
    def warn(self, code: str, message: str, path: str | None = None) -> None: ...


def normalize(value: str) -> str:
    return re.sub(r"[\s。.!！,，;；:：、]+", "", value).lower()


def only_generic(value: str) -> bool:
    remainder = normalize(value)
    for token in sorted({normalize(item) for item in GENERIC_TEXTS}, key=len, reverse=True):
        remainder = remainder.replace(token, "")
    return not remainder


def text(ctx: PacketContext, value: Any, label: str, min_len: int = 12) -> bool:
    if not isinstance(value, str) or not value.strip():
        ctx.error("runtime_packet_text_invalid", f"{label} 不能为空", label)
        return False
    if normalize(value) in GENERIC_TEXTS or only_generic(value) or len(value.strip()) < min_len:
        ctx.error(
            "runtime_packet_text_invalid",
            f"{label} 过于空泛或过短（至少 {min_len} 字），必须写实际观察或具体结论",
            label,
        )
        return False
    return True


def text_list(ctx: PacketContext, value: Any, label: str, min_items: int = 1) -> list[str]:
    if not isinstance(value, list) or len(value) < min_items:
        ctx.error("runtime_packet_list_invalid", f"{label} 至少需要 {min_items} 项", label)
        return []
    result: list[str] = []
    for index, item in enumerate(value):
        if not isinstance(item, str) or not item.strip():
            ctx.error("runtime_packet_list_invalid", f"{label}[{index}] 必须是非空字符串", label)
        else:
            result.append(item)
    return result


def expected_observed(ctx: PacketContext, value: dict[str, Any], label: str) -> None:
    expected = value.get("expected")
    observed = value.get("observed")
    text(ctx, expected, f"{label}.expected", min_len=8)
    text(ctx, observed, f"{label}.observed", min_len=12)
    if isinstance(expected, str) and isinstance(observed, str) and normalize(expected) == normalize(observed):
        ctx.error("runtime_packet_observation_copied", f"{label}.observed 不能照抄 expected，要写实际看到的现象", label)


def object_field(ctx: PacketContext, value: Any, label: str, allowed: tuple[str, ...]) -> dict[str, Any] | None:
    if not isinstance(value, dict):
        ctx.error("runtime_packet_object_invalid", f"{label} 必须是对象")
        return None
    unknown = sorted(set(value) - set(allowed))
    if unknown:
        ctx.error("runtime_packet_unknown_field", f"{label} 包含未注册字段：" + ", ".join(unknown), label)
    return value


def required_fields(ctx: PacketContext, value: dict[str, Any], keys: tuple[str, ...], label: str) -> bool:
    missing = [key for key in keys if key not in value]
    if missing:
        ctx.error("runtime_packet_required_field", f"{label} 缺少字段：" + ", ".join(missing), label)
        return False
    return True


def require_absent(ctx: PacketContext, key: str, message: str) -> None:
    if ctx.packet.get(key) not in (None, ""):
        ctx.error("runtime_packet_field_unexpected", message)


def is_runtime_packet_ref(ref: str) -> bool:
    parts = Path(ref.replace("\\", "/").strip()).parts
    return (
        len(parts) == 4
        and parts[3] == "packet.json"
        and parts[:2] in (("docs", "runtime-verification"), (".docs-harness", "runtime"))
    )


def is_live_e2e_criterion(criterion: dict[str, Any]) -> bool:
    return (
        criterion.get("acceptance_type") == "behavior_acceptance"
        and criterion.get("evidence_layer") in LIVE_E2E_EVIDENCE_LAYERS
    )


def _single_line_text(value: Any, label: str, min_len: int) -> str:
    if not isinstance(value, str) or not value.strip() or "\n" in value or "\r" in value:
        raise ValueError(f"{label} 必须是单行非空字符串")
    stripped = value.strip()
    if normalize(stripped) in GENERIC_TEXTS or only_generic(stripped) or len(stripped) < min_len:
        raise ValueError(f"{label} 过于空泛或过短（至少 {min_len} 字）")
    return stripped


def validate_criterion_expectations(
    pass_criteria: Any, fail_criteria: Any, *, required: bool = False
) -> tuple[str | None, str | None]:
    if pass_criteria is None and fail_criteria is None:
        if required:
            raise ValueError("live_e2e 实机标准必须同时填写 pass_criteria 与 fail_criteria")
        return None, None
    if pass_criteria is None or fail_criteria is None:
        raise ValueError("pass_criteria 与 fail_criteria 必须成对填写")
    passed = _single_line_text(pass_criteria, "pass_criteria", min_len=8)
    failed = _single_line_text(fail_criteria, "fail_criteria", min_len=8)
    if normalize(passed) == normalize(failed):
        raise ValueError("pass_criteria 与 fail_criteria 不能相同，必须明确区分通过条件与失败判定")
    return passed, failed


def normalize_live_e2e_config(raw: Any) -> dict[str, Any] | None:
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ValueError("live_e2e 必须是对象")
    unknown = sorted(set(raw) - set(LIVE_E2E_FIELDS))
    if unknown:
        raise ValueError("live_e2e 包含未注册字段：" + ", ".join(unknown))
    missing = [key for key in LIVE_E2E_REQUIRED_FIELDS if key not in raw]
    if missing:
        raise ValueError("live_e2e 缺少必填字段：" + ", ".join(missing))
    raw_deps = raw.get("real_dependencies")
    if not isinstance(raw_deps, list) or not raw_deps:
        raise ValueError("live_e2e.real_dependencies 必须是非空字符串数组")
    deps = [_single_line_text(item, f"live_e2e.real_dependencies[{idx}]", min_len=2) for idx, item in enumerate(raw_deps)]
    if len(deps) != len(set(deps)):
        raise ValueError("live_e2e.real_dependencies 不得重复")
    rounds = raw.get("max_fix_rounds", LIVE_E2E_DEFAULT_MAX_FIX_ROUNDS)
    if isinstance(rounds, bool) or not isinstance(rounds, int) or not (LIVE_E2E_MIN_FIX_ROUNDS <= rounds <= LIVE_E2E_MAX_FIX_ROUNDS):
        raise ValueError(f"live_e2e.max_fix_rounds 必须是 {LIVE_E2E_MIN_FIX_ROUNDS}-{LIVE_E2E_MAX_FIX_ROUNDS} 的整数")
    confirm = raw.get("confirm_before_run", LIVE_E2E_CONFIRM_DEFAULT)
    if not isinstance(confirm, bool):
        raise ValueError("live_e2e.confirm_before_run 必须是布尔值")
    return {
        "real_dependencies": deps,
        "environment": _single_line_text(raw.get("environment"), "live_e2e.environment", min_len=10),
        "isolation_and_cleanup": _single_line_text(raw.get("isolation_and_cleanup"), "live_e2e.isolation_and_cleanup", min_len=10),
        "deploy_command": _single_line_text(raw.get("deploy_command"), "live_e2e.deploy_command", min_len=6),
        "max_fix_rounds": rounds,
        "confirm_before_run": confirm,
    }


def validate_live_e2e_criteria(live_e2e: dict[str, Any] | None, criteria: list[dict[str, Any]]) -> list[str]:
    if not live_e2e:
        return []
    live = [item for item in criteria if is_live_e2e_criterion(item)]
    if not live:
        return ["live_e2e 验收资产至少需要 1 条 evidence_layer 为 local_runtime 或 real_device 的行为标准"]
    errors: list[str] = []
    for item in live:
        try:
            validate_criterion_expectations(item.get("pass_criteria"), item.get("fail_criteria"), required=True)
        except ValueError as exc:
            errors.append(f"criterion {item.get('id', '?')}: {exc}")
    return errors


def load_linked_acceptance(ctx: PacketContext, target: Path, raw_ref: Any) -> dict[str, Any] | None:
    if raw_ref is None:
        return None
    if not isinstance(raw_ref, str) or not raw_ref.strip() or "\\" in raw_ref:
        ctx.error("runtime_acceptance_ref_invalid", "acceptance_ref 必须是 docs/acceptance/<name>.json 相对路径", "acceptance_ref")
        return None
    rel = Path(raw_ref.strip())
    if rel.is_absolute() or ".." in rel.parts or rel.parent.as_posix() != "docs/acceptance" or rel.suffix != ".json":
        ctx.error("runtime_acceptance_ref_invalid", "acceptance_ref 必须指向 docs/acceptance/<name>.json（活跃验收资产）", "acceptance_ref")
        return None
    path = (target / rel).resolve()
    if not path.is_relative_to(target.resolve()) or path.is_symlink() or not path.is_file():
        ctx.error("runtime_acceptance_ref_missing", f"关联的 Acceptance 资产不存在：{raw_ref}", "acceptance_ref")
        return None
    try:
        asset = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        ctx.error("runtime_acceptance_ref_invalid", f"关联 Acceptance 无法读取：{exc}", "acceptance_ref")
        return None
    if not isinstance(asset, dict) or asset.get("schema_version") != ACCEPTANCE_ASSET_SCHEMA_VERSION:
        ctx.error("runtime_acceptance_ref_invalid", "acceptance_ref 指向的文件不是有效 Acceptance 资产", "acceptance_ref")
        return None
    if asset.get("asset_fingerprint") != fingerprint(asset):
        ctx.error("runtime_acceptance_fingerprint_invalid", "关联 Acceptance 资产指纹无效，标准可能被手工篡改", "acceptance_ref")
        return None
    return asset


def _validate_live_e2e_iterations(
    ctx: PacketContext,
    iterations: list[dict[str, Any]],
    has_defects: bool,
    max_fix_rounds: int,
) -> None:
    for item in iterations:
        ref = item.get("deploy_ref")
        if not isinstance(ref, str) or len(ref.strip()) < 4 or only_generic(ref):
            ctx.error("runtime_live_e2e_deploy_ref_missing", f"{item['label']}.deploy_ref 不能为空，须记录部署版本/构建标识", f"{item['label']}.deploy_ref")
    failed = [item for item in iterations if item.get("status") == "failed"]
    if len(failed) > max_fix_rounds:
        ctx.warn("runtime_live_e2e_rounds_exceeded", f"失败迭代轮次（{len(failed)}）超过 live_e2e.max_fix_rounds（{max_fix_rounds}），请确认未发生失控循环或临时补丁堆积")
    if not has_defects or len(iterations) < 2:
        return
    final = iterations[-1]
    prev_failed_refs = [item["deploy_ref"] for item in iterations[:-1] if item.get("status") == "failed" and isinstance(item.get("deploy_ref"), str)]
    final_ref = final.get("deploy_ref")
    if prev_failed_refs and isinstance(final_ref, str) and normalize(final_ref) == normalize(prev_failed_refs[-1]):
        ctx.error("runtime_live_e2e_deploy_unchanged", "存在缺陷修复时，最终通过轮 deploy_ref 必须不同于前一失败轮，证明修复后已重新部署/重启测试环境", f"{final['label']}.deploy_ref")
    if not final.get("rechecked_criteria"):
        ctx.error("runtime_live_e2e_final_regression_missing", "存在缺陷修复时，最终通过轮必须填写 rechecked_criteria，证明在终版部署上完成了复测与回归", f"{final['label']}.rechecked_criteria")


def validate_acceptance_alignment(
    ctx: PacketContext,
    acceptance: dict[str, Any] | None,
    root_kind: str,
    flow_criteria: list[tuple[str, str]],
    iterations: list[dict[str, Any]],
    has_defects: bool,
) -> None:
    if acceptance is None:
        if flow_criteria and not ctx.packet.get("acceptance_ref"):
            ctx.error("runtime_acceptance_ref_required", "flows[].criterion_id 需要顶层 acceptance_ref 指向对应 Acceptance 资产")
        if any(item.get("rechecked_criteria") for item in iterations) and not ctx.packet.get("acceptance_ref"):
            ctx.error("runtime_acceptance_ref_required", "iterations[].rechecked_criteria 需要顶层 acceptance_ref 指向对应 Acceptance 资产")
        return
    valid_ids = {item["id"] for item in acceptance.get("criteria", []) if isinstance(item, dict) and isinstance(item.get("id"), str)}
    for label, cid in flow_criteria:
        if cid not in valid_ids:
            ctx.error("runtime_acceptance_criterion_unknown", f"{label}.criterion_id 不存在于关联 Acceptance：{cid}", label)
    for item in iterations:
        for cid in item.get("rechecked_criteria") or ():
            if cid not in valid_ids:
                ctx.error("runtime_acceptance_criterion_unknown", f"{item['label']}.rechecked_criteria 包含未知标准：{cid}", item["label"])
    live_e2e = acceptance.get("live_e2e")
    if not isinstance(live_e2e, dict):
        return
    if root_kind != "committed" or ctx.packet.get("risk") != "complex":
        ctx.error("runtime_live_e2e_location_invalid", "live_e2e 运行态证据包必须放在 docs/runtime-verification/<task>/packet.json 且 risk=complex")
    env = ctx.packet.get("environment")
    if isinstance(env, dict) and env.get("mock") is not False:
        ctx.error("runtime_live_e2e_mock_forbidden", "live_e2e 实机全量验收禁止 environment.mock=true，必须真实调用目标环境与依赖", "environment.mock")
    live_ids = [item["id"] for item in acceptance.get("criteria", []) if isinstance(item, dict) and is_live_e2e_criterion(item)]
    covered = {cid for _, cid in flow_criteria}
    missing = [cid for cid in live_ids if cid not in covered]
    if missing:
        ctx.error("runtime_live_e2e_criteria_uncovered", "live_e2e 证据包漏测冻结 Acceptance 实机标准：" + "、".join(missing), "flows")
    rounds = live_e2e.get("max_fix_rounds", LIVE_E2E_DEFAULT_MAX_FIX_ROUNDS)
    _validate_live_e2e_iterations(ctx, iterations, has_defects, rounds if isinstance(rounds, int) else LIVE_E2E_DEFAULT_MAX_FIX_ROUNDS)


def git_ignored_set(target: Path, paths: list[Path]) -> set[Path] | None:
    inside = subprocess.run(
        ["git", "-C", str(target), "rev-parse", "--is-inside-work-tree"],
        capture_output=True, text=True, check=False,
    )
    if inside.returncode != 0:
        return None
    rel_map = {p.relative_to(target).as_posix(): p for p in dict.fromkeys(paths) if p.is_relative_to(target)}
    if not rel_map:
        return set()
    payload = ("\0".join(rel_map) + "\0").encode("utf-8")
    result = subprocess.run(
        ["git", "-C", str(target), "check-ignore", "--stdin", "-z"],
        input=payload, capture_output=True, check=False,
    )
    if result.returncode == 1:
        return set()
    if result.returncode != 0:
        return None
    text = result.stdout.decode("utf-8", errors="replace")
    return {rel_map[item] for item in text.split("\0") if item in rel_map}


def validate_ui_visual_review(
    ctx: PacketContext,
    ui: dict[str, Any],
    viewport_size_by_ref: dict[str, str],
    *,
    require_review: bool,
) -> None:
    review = ui.get("visual_review")
    if review is None:
        if require_review:
            ctx.error(
                "runtime_ui_visual_review_missing",
                "关联 acceptance_ref 的 UI 运行态证据必须包含 ui.visual_review（产品视觉总监子智能体审查记录）",
                "ui.visual_review",
            )
        return
    obj = object_field(ctx, review, "ui.visual_review", VISUAL_REVIEW_FIELDS)
    if obj is None or not required_fields(ctx, obj, VISUAL_REVIEW_REQUIRED_FIELDS, "ui.visual_review"):
        return
    reviewer = obj.get("reviewer")
    if reviewer not in VISUAL_REVIEWERS:
        ctx.error("runtime_ui_visual_review_invalid", "ui.visual_review.reviewer 仅接受 " + "/".join(VISUAL_REVIEWERS), "ui.visual_review.reviewer")
    fallback_reason = obj.get("fallback_reason")
    if reviewer == "fallback_self":
        text(ctx, fallback_reason, "ui.visual_review.fallback_reason", min_len=12)
    elif reviewer == "product_visual_director_subagent" and fallback_reason not in (None, ""):
        ctx.error("runtime_ui_visual_review_invalid", "由产品视觉总监子智能体审查时不要填写 fallback_reason", "ui.visual_review.fallback_reason")
    verdict = obj.get("verdict")
    if verdict not in VISUAL_REVIEW_VERDICTS:
        ctx.error("runtime_ui_visual_review_invalid", "ui.visual_review.verdict 仅接受 " + "/".join(VISUAL_REVIEW_VERDICTS), "ui.visual_review.verdict")
    elif verdict != "approved":
        ctx.error("runtime_ui_visual_review_unapproved", "ui.visual_review.verdict 必须为 approved；仍为 changes_requested 时须修复重截并复审通过", "ui.visual_review.verdict")
    reviewed = text_list(ctx, obj.get("reviewed_screenshots"), "ui.visual_review.reviewed_screenshots", min_items=2)
    if reviewed:
        if len(reviewed) != len(set(reviewed)):
            ctx.error("runtime_ui_visual_review_screenshots_invalid", "ui.visual_review.reviewed_screenshots 不能重复引用同一截图", "ui.visual_review.reviewed_screenshots")
        unknown_refs = [ref for ref in reviewed if ref not in viewport_size_by_ref]
        if unknown_refs:
            ctx.error("runtime_ui_visual_review_screenshots_invalid", "ui.visual_review.reviewed_screenshots 必须是 ui.viewports 中的真实截图：" + "、".join(unknown_refs), "ui.visual_review.reviewed_screenshots")
        elif len({viewport_size_by_ref[ref] for ref in reviewed}) < 2:
            ctx.error("runtime_ui_visual_review_screenshots_invalid", "ui.visual_review.reviewed_screenshots 至少需覆盖 2 个不同尺寸视口的真实截图", "ui.visual_review.reviewed_screenshots")
    findings = text_list(ctx, obj.get("findings"), "ui.visual_review.findings", min_items=1)
    for idx, item in enumerate(findings):
        text(ctx, item, f"ui.visual_review.findings[{idx}]", min_len=12)


def validate_viewport_identity(
    ctx: PacketContext,
    label: str,
    viewport: dict[str, Any],
    sizes: set[str],
    seen_size_themes: set[tuple[str, str | None]],
    size_themes: dict[str, set[str | None]],
) -> str | None:
    text(ctx, viewport.get("name"), f"{label}.name", min_len=2)
    theme = viewport.get("theme")
    theme_valid = True
    if theme is not None and theme not in VIEWPORT_THEMES:
        ctx.error("runtime_ui_viewport_theme", f"{label}.theme 仅接受 " + "/".join(VIEWPORT_THEMES), f"{label}.theme")
        theme_valid = False
    size = viewport.get("size")
    if not isinstance(size, str) or not VIEWPORT_PATTERN.fullmatch(size):
        ctx.error("runtime_ui_viewport_size", f"{label}.size 必须形如 1440x900", f"{label}.size")
        return None
    if not theme_valid:
        sizes.add(size)
        return size
    key = (size, theme)
    if key in seen_size_themes:
        tag = f" ({theme})" if theme else ""
        ctx.error("runtime_ui_viewport_duplicate", f"视口 {size}{tag} 重复，不能用同一视口冒充多视口", label)
    elif size in size_themes and (theme is None or None in size_themes[size]):
        ctx.error("runtime_ui_viewport_duplicate", f"视口尺寸 {size} 重复出现时须通过 theme（light/dark）明确区分主题", label)
    else:
        sizes.add(size)
        seen_size_themes.add(key)
        size_themes.setdefault(size, set()).add(theme)
    return size
