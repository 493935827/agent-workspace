"use client";

import "./workbench.css";

import { useCallback, useEffect, useState } from "react";

import { ThemeProvider } from "@openuidev/intelligent-ui-library";
import { useThemeModePreference } from "@openuidev/react-ui";

import { ChatCabin } from "./chat-cabin";
import { ConnectionPanel } from "./connection-panel";
import {
  fetchWorkbenchStatus,
  postSerialAction,
  type EngineResult,
  type WorkbenchMode,
  type WorkbenchStatus,
} from "./serial-contract";
import { StatusBadge, type StatusTone } from "./status-badge";
import { Terminal } from "./terminal";

interface WorkbenchNotice {
  tone: "ok" | "warn" | "danger";
  text: string;
}

function describeError(err: unknown): string {
  return err instanceof Error ? err.message : String(err);
}

/** 引擎拒绝（含 interlock blocked）→ 面板提示文案。 */
function describeFailure(action: string, result: EngineResult): WorkbenchNotice {
  if (result.blocked === "manual-mode") {
    return {
      tone: "warn",
      text: `引擎已拦截 ${result.op ?? action}（manual 模式）：请在聊天区右上角切回 Agent 模式后重试。`,
    };
  }
  return { tone: "danger", text: result.message ?? result.error ?? `${action} 失败` };
}

/**
 * 固定壳根：状态唯一持有者。mode/端口态真源在引擎（SimEngine globalThis 单例），
 * 壳只经 REST 读写并在每次写后 GET /api/workbench/status 对账（不乐观锁）；
 * mode 初值取 status，不直读 env（contract §固定壳）。
 * 布局：侧区（连接面板 + 终端流 + 状态灯）+ 主区聊天舱。
 */
export function Workbench() {
  const { setPreference, mode: themeMode } = useThemeModePreference();
  const [status, setStatus] = useState<WorkbenchStatus | null>(null);
  const [statusError, setStatusError] = useState<string | null>(null);
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [notice, setNotice] = useState<WorkbenchNotice | null>(null);
  const [refreshTick, setRefreshTick] = useState(0);

  const refreshStatus = useCallback(async () => {
    try {
      const next = await fetchWorkbenchStatus();
      setStatus(next);
      setStatusError(null);
    } catch (err) {
      setStatusError(describeError(err));
    }
  }, []);

  // 挂载首次拉取：mode 初值与端口态全部来自引擎对账（不直读 env）。
  // setState 全部在 then 回调里（react-hooks/set-state-in-effect 合规）；
  // 写后对账走 refreshStatus（事件回调语境，可直呼）。
  useEffect(() => {
    let cancelled = false;
    fetchWorkbenchStatus().then(
      (next) => {
        if (cancelled) return;
        setStatus(next);
        setStatusError(null);
      },
      (err) => {
        if (cancelled) return;
        setStatusError(describeError(err));
      },
    );
    return () => {
      cancelled = true;
    };
  }, []);

  const runAction = useCallback(
    async (
      key: string,
      run: () => Promise<EngineResult>,
      successText: (result: EngineResult) => string,
    ) => {
      setBusyAction(key);
      setNotice(null);
      try {
        const result = await run();
        setNotice(
          result.ok
            ? { tone: "ok", text: successText(result) }
            : describeFailure(key, result),
        );
      } catch (err) {
        setNotice({ tone: "danger", text: `${key} 请求失败：${describeError(err)}` });
      } finally {
        setBusyAction(null);
        // 写后对账（不乐观锁）：拉 status + tick 让面板重取 /api/serial/ports。
        void refreshStatus();
        setRefreshTick((n) => n + 1);
      }
    },
    [refreshStatus],
  );

  const changeMode = useCallback(
    (next: WorkbenchMode) => {
      void runAction(
        "mode",
        () => postSerialAction("mode", { mode: next }),
        () =>
          next === "agent"
            ? "已切到 Agent 模式：助手可执行写操作。"
            : "已切到 Manual 模式：引擎将拦截一切写操作。",
      );
    },
    [runAction],
  );

  const openPort = useCallback(
    (port: string) => {
      void runAction(
        "open",
        () => postSerialAction("open", { port }),
        (result) => {
          const banner =
            typeof result.banner === "string" && result.banner.length > 0
              ? ` — ${result.banner}`
              : "";
          const already = result.already_open === true ? "（已处于打开态）" : "";
          return `${port} 已打开${banner}${already}`;
        },
      );
    },
    [runAction],
  );

  const closePort = useCallback(() => {
    void runAction(
      "close",
      () => postSerialAction("close"),
      (result) =>
        typeof result.note === "string" && result.note.includes("not open")
          ? "端口本来就未打开。"
          : "端口已关闭。",
    );
  }, [runAction]);

  const configurePort = useCallback(
    (port: string, baud: number) => {
      void runAction(
        "configure",
        () => postSerialAction("configure", { port, baud }),
        (result) => {
          const config = result.config as { baud?: number } | undefined;
          return `${port} 配置已应用（${typeof config?.baud === "number" ? config.baud : baud} bps）。`;
        },
      );
    },
    [runAction],
  );

  const mode = status?.mode ?? null;
  const modeTone: StatusTone =
    mode === "manual" ? "warn" : mode === "agent" ? "ok" : "idle";
  const openLabel = status ? (status.open ? `${status.port ?? "?"} 已打开` : "未开口") : "…";
  const openTone: StatusTone = status?.open ? "ok" : "idle";
  const busy = busyAction !== null;

  return (
    <ThemeProvider mode={themeMode}>
      <div className="workbench">
        <aside className="workbench__side">
          <header className="workbench__side-head">
            <h1 className="workbench__title">串口工作台</h1>
            <div className="workbench__lights">
              <StatusBadge label="模式" value={mode ?? "…"} tone={modeTone} />
              <StatusBadge label="引擎" value={status?.engine ?? "…"} tone="idle" />
              <StatusBadge label="端口" value={openLabel} tone={openTone} />
            </div>
          </header>

          {notice && (
            <p className={`workbench__notice workbench__notice--${notice.tone}`} role="status">
              {notice.text}
            </p>
          )}
          {statusError && (
            <p className="workbench__notice workbench__notice--danger" role="alert">
              status 拉取失败：{statusError}
            </p>
          )}

          <ConnectionPanel
            status={status}
            busy={busy}
            refreshTick={refreshTick}
            onOpenPort={openPort}
            onClosePort={closePort}
            onConfigure={configurePort}
          />
          <Terminal />
        </aside>
        <main className="workbench__main">
          <ChatCabin
            themeMode={themeMode}
            onThemePreferenceChange={setPreference}
            mode={mode}
            modePending={busyAction === "mode"}
            onModeChange={changeMode}
          />
        </main>
      </div>
    </ThemeProvider>
  );
}
