"use client";

import { defineComponent } from "@openuidev/react-lang";
import { z } from "zod/v4";

const mono =
  'var(--openui-intelligent-mono, ui-monospace, SFMono-Regular, Menlo, Consolas, monospace)';
const muted =
  'var(--openui-intelligent-muted, var(--openui-text-neutral-secondary, oklch(0.097 0 0 / 0.6)))';
const ink =
  'var(--openui-intelligent-ink, var(--openui-text-neutral-primary, oklch(0.097 0 0)))';
const info =
  'var(--openui-intelligent-info, var(--openui-intelligent-ink, var(--openui-text-neutral-primary, oklch(0.097 0 0))))';
const success =
  'var(--openui-intelligent-success, var(--openui-text-success-primary, oklch(0.448 0.108 151.328)))';

const dirColor: Record<"TX" | "RX" | "SYS", string> = {
  TX: info,
  RX: success,
  SYS: muted,
};

const LogLineSchema = z.object({
  t: z.string(),
  dir: z.enum(["TX", "RX", "SYS"]),
  text: z.string(),
});

const LogExcerptSchema = z.object({
  title: z.string(),
  lines: z.array(LogLineSchema),
  maxLines: z.number().optional(),
});

/** 串口日志摘录面板（契约 §组件）；位置式 props：title、lines 必填在前，maxLines 可选在后。 */
export const LogExcerpt = defineComponent({
  name: "LogExcerpt",
  description:
    '日志摘录面板：等宽字体逐行渲染串口日志，按方向着色（TX=主机发出、RX=设备返回、SYS=系统事件）。title 是面板标题；lines 是日志行数组，每行 t 为 "HH:MM:SS.mmm" 时间戳字符串、dir 为 "TX"/"RX"/"SYS"、text 为日志原文；maxLines 是最多渲染的行数（默认 200），超出时保留最近的行。展示 serial_get_log 的 entries 或采集期间的日志时用它，不要用 Code 或 List 逐行拼。',
  props: LogExcerptSchema,
  component: ({ props }) => {
    const max = props.maxLines ?? 200;
    const shown = props.lines.slice(-max);
    const omitted = props.lines.length - shown.length;
    return (
      <div style={{ display: "flex", flexDirection: "column", gap: 8, minWidth: 0 }}>
        <div style={{ fontSize: 13, fontWeight: 600, color: ink }}>
          {props.title}
          {omitted > 0 && (
            <span style={{ fontWeight: 400, color: muted }}>（已省略最早 {omitted} 行）</span>
          )}
        </div>
        {shown.length === 0 ? (
          <div style={{ fontFamily: mono, fontSize: 12, color: muted }}>（暂无日志行）</div>
        ) : (
          <div
            style={{
              fontFamily: mono,
              fontSize: 12,
              lineHeight: 1.6,
              display: "flex",
              flexDirection: "column",
              gap: 2,
              overflowX: "auto",
              whiteSpace: "pre-wrap",
              wordBreak: "break-all",
            }}
          >
            {shown.map((line, index) => (
              <div key={index} style={{ display: "flex", gap: 8 }}>
                <span
                  style={{
                    color: muted,
                    fontVariantNumeric: "tabular-nums",
                    flexShrink: 0,
                  }}
                >
                  {line.t}
                </span>
                <span style={{ color: dirColor[line.dir], fontWeight: 600, flexShrink: 0, width: 26 }}>
                  {line.dir}
                </span>
                <span style={{ color: ink }}>{line.text}</span>
              </div>
            ))}
          </div>
        )}
      </div>
    );
  },
});
