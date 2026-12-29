"use client";

export type StatusTone = "ok" | "warn" | "danger" | "idle";

interface StatusBadgeProps {
  label: string;
  value: string;
  tone: StatusTone;
}

/** 状态灯：固定壳侧栏与终端头部共用的小型指示徽章。 */
export function StatusBadge({ label, value, tone }: StatusBadgeProps) {
  return (
    <span className={`wb-badge wb-badge--${tone}`} title={`${label}：${value}`}>
      <span aria-hidden className="wb-badge__dot" />
      <span className="wb-badge__label">{label}</span>
      <span className="wb-badge__value">{value}</span>
    </span>
  );
}
