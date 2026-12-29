"use client";

import { Component, type ReactNode } from "react";

import { OpenUIWordmark } from "@/components/openui-wordmark";
import { usePersistedModel } from "@/hooks/use-persisted-model";
import { MODEL_OPTIONS } from "@/lib/models";
import { library } from "@/lib/library";
import { OPENUI_LOGO, STARTERS } from "@/lib/starters";
import { ThemeProvider } from "@openuidev/intelligent-ui-library";
import {
  AgentInterface,
  fetchLLM,
  langGraphAdapter,
  langGraphMessageFormat,
  ModelSwitcher,
  useOpenuiCloudStorage,
  WelcomeMascot,
} from "@openuidev/react-ui";

import { ModeSwitch } from "./mode-switch";
import type { WorkbenchMode } from "./serial-contract";

interface ChatCabinProps {
  /** 解析后的主题模式（useThemeModePreference，由壳根统一持有）。 */
  themeMode: "light" | "dark";
  onThemePreferenceChange: (next: "light" | "dark" | "system") => void;
  /** 引擎模式（status 对账值；status 尚未到达时为 null）。 */
  mode: WorkbenchMode | null;
  modePending: boolean;
  onModeChange: (next: WorkbenchMode) => void;
}

/**
 * 聊天舱错误边界：云存储/网关异常只降级聊天区，
 * 左侧连接面板与终端流照常工作（contract §固定壳）。
 */
class CabinErrorBoundary extends Component<
  { children: ReactNode },
  { error: Error | null }
> {
  state: { error: Error | null } = { error: null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  componentDidCatch(error: Error) {
    console.error("[workbench] 聊天舱崩溃：", error);
  }

  private reset = () => {
    this.setState({ error: null });
  };

  render() {
    if (this.state.error) {
      return (
        <div className="wb-cabin-fallback" role="alert">
          <p className="wb-cabin-fallback__title">聊天舱暂时不可用</p>
          <p className="wb-cabin-fallback__hint">
            云存储或 /api/chat 异常；左侧连接面板与终端流不受影响，可继续手动操作。
          </p>
          <button type="button" className="wb-btn" onClick={this.reset}>
            重试
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}

/**
 * 聊天舱：接线完整保留 scaffold cloud-chat.tsx 全部能力
 * （storage/llm/fetchLLM/langGraphAdapter/starters/library/ThemeProvider/
 * ModelSwitcher/Welcome），布局为工作台版（AC-19：全新 UI，不逐字复用 demo）。
 * 组件库经 @/lib/library 取生成区扩展库（impl-genui 落地后自动生效）。
 */
export function ChatCabin({
  themeMode,
  onThemePreferenceChange,
  mode,
  modePending,
  onModeChange,
}: ChatCabinProps) {
  const [selectedModel, setSelectedModel] = usePersistedModel();

  const llm = fetchLLM({
    url: "/api/chat",
    streamAdapter: langGraphAdapter(),
    messageFormat: langGraphMessageFormat,
    body: { model: selectedModel },
  });

  const storage = useOpenuiCloudStorage({
    token: "/api/frontend-token",
    apiBaseUrl: "https://api.thesys.dev",
    features: { artifact: false },
  });

  const modelSwitcher = (
    <ModelSwitcher
      models={MODEL_OPTIONS}
      value={selectedModel}
      onValueChange={setSelectedModel}
    />
  );
  const modeSwitch = (
    <ModeSwitch mode={mode} pending={modePending} onChange={onModeChange} />
  );

  return (
    <CabinErrorBoundary>
      <ThemeProvider mode={themeMode}>
        <AgentInterface
          storage={storage}
          llm={llm}
          componentLibrary={library}
          logoUrl={OPENUI_LOGO}
          theme={{ mode: themeMode }}
          starters={STARTERS}
        >
          <AgentInterface.SidebarHeader
            agentName={<OpenUIWordmark mode={themeMode} />}
          />
          <AgentInterface.SidebarFooter>
            <AgentInterface.ThemeModeToggle
              mode={themeMode}
              onModeChange={onThemePreferenceChange}
            />
          </AgentInterface.SidebarFooter>
          <AgentInterface.MobileHeader
            agentName=""
            logo={modelSwitcher}
            actions={modeSwitch}
          />
          <AgentInterface.ThreadHeader
            showChatTitle={false}
            start={modelSwitcher}
            end={modeSwitch}
          />
          <AgentInterface.Welcome
            image={<WelcomeMascot />}
            title="今天要调试哪台设备？"
            description="描述任务，8 个串口工具驱动 SimEngine；写操作受右上角模式开关约束。"
            starterVariant="card"
            glowAnimation
          />
        </AgentInterface>
      </ThemeProvider>
    </CabinErrorBoundary>
  );
}
