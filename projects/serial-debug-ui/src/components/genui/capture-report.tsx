"use client";

import { defineComponent } from "@openuidev/react-lang";
import { z } from "zod/v4";

const mono =
  'var(--openui-intelligent-mono, ui-monospace, SFMono-Regular, Menlo, Consolas, monospace)';
const muted =
  'var(--openui-intelligent-muted, var(--openui-text-neutral-secondary, oklch(0.097 0 0 / 0.6)))';
const ink =
  'var(--openui-intelligent-ink, var(--openui-text-neutral-primary, oklch(0.097 0 0)))';
const warning =
  'var(--openui-intelligent-warning, var(--openui-text-alert-primary, oklch(0.476 0.103 61.907)))';

const CaptureReportSchema = z.object({
  duration_ms: z.number(),
  bytes: z.number(),
  lines: z.number(),
  errors: z.number(),
  path: z.string().optional(),
});

/** 采集报告指标条（契约 §组件，props 序经 D8 核准）；必填在前，path 可选在后。 */
export const CaptureReport = defineComponent({
  name: "CaptureReport",
  description:
    '采集报告：以指标条展示一次 serial_capture 的统计结果。duration_ms 是采集时长，单位毫秒；bytes 是期间收到的近似字节数；lines 是期间新增日志行数；errors 是错误响应计数（大于 0 时以警示色标出）；path 是数据落盘路径（当前版本仅内存统计，为空时不显示）。展示采集统计时用它，ADC 波形等可视化另行用 Chart 组合。',
  props: CaptureReportSchema,
  component: ({ props }) => {
    const metrics = [
      { label: "采集时长", value: `${props.duration_ms} ms` },
      { label: "数据量", value: `${props.bytes} B` },
      { label: "日志行", value: `${props.lines}` },
      {
        label: "错误",
        value: `${props.errors}`,
        color: props.errors > 0 ? warning : ink,
      },
    ];
    return (
      <div style={{ display: "flex", flexDirection: "column", gap: 8, minWidth: 0 }}>
        <div style={{ display: "flex", gap: 24, flexWrap: "wrap" }}>
          {metrics.map((metric) => (
            <div key={metric.label} style={{ display: "flex", flexDirection: "column", gap: 2 }}>
              <span style={{ fontSize: 12, color: muted }}>{metric.label}</span>
              <span
                style={{
                  fontFamily: mono,
                  fontVariantNumeric: "tabular-nums",
                  fontSize: 15,
                  fontWeight: 600,
                  color: metric.color,
                }}
              >
                {metric.value}
              </span>
            </div>
          ))}
        </div>
        {props.path && (
          <div style={{ fontSize: 12, color: muted }}>
            落盘：
            <span style={{ fontFamily: mono }}>{props.path}</span>
          </div>
        )}
      </div>
    );
  },
});
