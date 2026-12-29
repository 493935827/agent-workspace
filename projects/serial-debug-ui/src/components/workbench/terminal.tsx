"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import type { LogLine } from "./serial-contract";
import { StatusBadge, type StatusTone } from "./status-badge";

/** UI 侧缓冲上限（引擎环形缓冲 ≤80 行；这里放宽以容纳长会话）。 */
const MAX_UI_LINES = 600;
/** 浏览器放弃自动重连（404/网络拒绝等）时的手动重建退避。 */
const RECONNECT_DELAY_MS = 2500;
/** 距底部小于该像素视为「贴着底部」。 */
const FOLLOW_THRESHOLD_PX = 32;

type ConnState = "connecting" | "connected" | "reconnecting";

const CONN_LABEL: Record<ConnState, string> = {
  connecting: "连接中",
  connected: "已连接",
  reconnecting: "重连中",
};

const CONN_TONE: Record<ConnState, StatusTone> = {
  connecting: "warn",
  connected: "ok",
  reconnecting: "warn",
};

/**
 * 终端流：EventSource 订阅 GET /api/terminal/stream（仅在 useEffect 内创建，
 * 卸载即 close）。契约（D5/A4）：连接即按序全量 snapshot（≤80 行）后增量，
 * 无 Last-Event-ID —— 因此每次 open（含重连）先清空 UI 行再等 snapshot，
 * 重连不产生重复行；断线重连=重建 EventSource。
 * 自动滚动 + 上滚暂停 + 清屏（仅清 UI，不动引擎缓冲）。
 */
export function Terminal() {
  const [lines, setLines] = useState<LogLine[]>([]);
  const [conn, setConn] = useState<ConnState>("connecting");
  const [follow, setFollow] = useState(true);
  const [attempt, setAttempt] = useState(0);
  const scrollRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    let retryTimer: number | undefined;
    const source = new EventSource("/api/terminal/stream");

    source.onopen = () => {
      setConn("connected");
      // 重连 = 重新拿全量 snapshot（D5）——先清空，避免与旧行重复。
      setLines([]);
    };
    source.onmessage = (event: MessageEvent<string>) => {
      try {
        const line = JSON.parse(event.data) as LogLine;
        if (typeof line?.dir !== "string" || typeof line?.text !== "string") return;
        setLines((prev) => {
          const next =
            prev.length >= MAX_UI_LINES
              ? prev.slice(prev.length - MAX_UI_LINES + 1)
              : prev.slice();
          next.push(line);
          return next;
        });
      } catch {
        // 非 JSON 帧直接跳过（协议内 data 恒为单行 LogLine JSON）。
      }
    };
    source.onerror = () => {
      setConn("reconnecting");
      if (source.readyState === EventSource.CLOSED) {
        retryTimer = window.setTimeout(() => setAttempt((n) => n + 1), RECONNECT_DELAY_MS);
      }
    };

    return () => {
      window.clearTimeout(retryTimer);
      source.close();
    };
  }, [attempt]);

  // 跟随滚动：新行到达且处于跟随态时贴底（纯 DOM 操作，无 setState）。
  useEffect(() => {
    if (!follow) return;
    const el = scrollRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [lines, follow]);

  const handleScroll = useCallback(() => {
    const el = scrollRef.current;
    if (!el) return;
    const atBottom =
      el.scrollHeight - el.scrollTop - el.clientHeight < FOLLOW_THRESHOLD_PX;
    setFollow(atBottom);
  }, []);

  const jumpToLatest = useCallback(() => {
    setFollow(true);
    const el = scrollRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, []);

  const clearScreen = useCallback(() => {
    setLines([]);
  }, []);

  return (
    <section className="wb-terminal" aria-label="串口终端流">
      <header className="wb-terminal__head">
        <span className="wb-terminal__title">串口终端</span>
        <StatusBadge label="SSE" value={CONN_LABEL[conn]} tone={CONN_TONE[conn]} />
        <span className="wb-terminal__count">{lines.length} 行</span>
        <span aria-hidden className="wb-terminal__spacer" />
        {!follow && (
          <button type="button" className="wb-btn wb-btn--small" onClick={jumpToLatest}>
            回到最新 ↓
          </button>
        )}
        <button type="button" className="wb-btn wb-btn--small" onClick={clearScreen}>
          清屏
        </button>
      </header>
      <div className="wb-terminal__scroll" ref={scrollRef} onScroll={handleScroll}>
        {lines.length === 0 ? (
          <p className="wb-terminal__empty">
            等待串口数据…打开端口后，TX/RX/SYS 日志会实时出现在这里。
          </p>
        ) : (
          lines.map((line, index) => (
            <div
              key={index}
              className={`wb-term-line wb-term-line--${line.dir.toLowerCase()}`}
            >
              <span className="wb-term-line__t">{line.t}</span>
              <span className="wb-term-line__dir">{line.dir}</span>
              <span className="wb-term-line__text">{line.text}</span>
            </div>
          ))
        )}
      </div>
    </section>
  );
}
