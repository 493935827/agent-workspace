"use client";

import type { WorkbenchMode } from "./serial-contract";

interface ModeSwitchProps {
  /** 当前模式；GET /api/workbench/status 尚未到达时为 null（两段都不可按）。 */
  mode: WorkbenchMode | null;
  pending: boolean;
  onChange: (next: WorkbenchMode) => void;
}

const OPTIONS: { value: WorkbenchMode; label: string; title: string }[] = [
  {
    value: "agent",
    label: "Agent",
    title: "Agent 模式：助手可执行写操作（configure/open/send/capture）",
  },
  {
    value: "manual",
    label: "Manual",
    title: "Manual 模式：引擎 interlock 拦截一切写操作",
  },
];

/**
 * 模式开关 + 状态灯。真源在引擎（GET /api/workbench/status 对账），
 * 切换即 POST /api/serial/mode 后由根组件对账（contract §固定壳）。
 * 桌面放 ThreadHeader.end，移动放 MobileHeader.actions。
 */
export function ModeSwitch({ mode, pending, onChange }: ModeSwitchProps) {
  return (
    <div className="wb-mode-switch" role="group" aria-label="工作台模式开关">
      {OPTIONS.map((option) => {
        const active = mode === option.value;
        return (
          <button
            key={option.value}
            type="button"
            className="wb-mode-switch__opt"
            aria-pressed={active}
            disabled={pending || mode === null || active}
            title={option.title}
            onClick={() => onChange(option.value)}
          >
            <span aria-hidden className="wb-mode-switch__dot" />
            {option.label}
          </button>
        );
      })}
    </div>
  );
}
