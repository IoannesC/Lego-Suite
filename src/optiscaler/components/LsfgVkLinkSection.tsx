import { useCallback, useEffect, useState } from "react";
import { ButtonItem, Field, PanelSectionRow } from "@decky/ui";
import { toaster } from "@decky/api";
import { getLsfgGameStatus, linkGameLsfg, unlinkGameLsfg } from "../api";
import { GameInfo } from "../types/index";
import t from "../../i18n/i18n";

export const readLiveAppLaunchOptions = (
  appId: number,
  timeoutMs = 1500
): Promise<{ hasLive: boolean; launchOptions: string }> =>
  new Promise((resolve) => {
    if (
      typeof SteamClient === "undefined" ||
      !SteamClient?.Apps?.RegisterForAppDetails ||
      !Number.isFinite(appId)
    ) {
      resolve({ hasLive: false, launchOptions: "" });
      return;
    }

    let settled = false;
    let unregister = () => {};

    const timeout = window.setTimeout(() => {
      if (settled) return;
      settled = true;
      try {
        unregister();
      } catch {}
      resolve({ hasLive: false, launchOptions: "" });
    }, timeoutMs);

    try {
      const registration = SteamClient.Apps.RegisterForAppDetails(
        appId,
        (details: { strLaunchOptions?: string }) => {
          if (settled) return;
          settled = true;
          window.clearTimeout(timeout);
          try {
            unregister();
          } catch {}
          if (details && typeof details.strLaunchOptions === "string") {
            resolve({ hasLive: true, launchOptions: details.strLaunchOptions });
          } else {
            resolve({ hasLive: false, launchOptions: "" });
          }
        }
      );
      if (registration?.unregister) {
        unregister = registration.unregister;
      }
    } catch {
      if (!settled) {
        settled = true;
        window.clearTimeout(timeout);
        resolve({ hasLive: false, launchOptions: "" });
      }
    }
  });

const writeAppLaunchOptions = (appId: number, options: string): void => {
  if (typeof SteamClient !== "undefined" && SteamClient?.Apps?.SetAppLaunchOptions) {
    SteamClient.Apps.SetAppLaunchOptions(appId, options);
  }
};

interface LsfgVkLinkSectionProps {
  selectedGame: GameInfo | null;
  onLaunchOptionsUpdated?: (appid: string, newOptions: string) => void;
}

export function LsfgVkLinkSection({
  selectedGame,
  onLaunchOptionsUpdated,
}: LsfgVkLinkSectionProps) {
  const [linked, setLinked] = useState<boolean>(false);
  const [statusLoading, setStatusLoading] = useState<boolean>(false);
  const [busy, setBusy] = useState<boolean>(false);
  const [scriptExists, setScriptExists] = useState<boolean>(true);
  const [feedback, setFeedback] = useState<{ text: string; isError?: boolean } | null>(null);

  const appIdStr = selectedGame ? String(selectedGame.appid) : "";
  const steamAppIdStr = selectedGame ? String(selectedGame.launcher_appid || selectedGame.appid) : "";

  const refreshStatus = useCallback(async () => {
    if (!selectedGame || !steamAppIdStr) {
      setLinked(false);
      setFeedback(null);
      return;
    }

    setStatusLoading(true);
    try {
      const live = await readLiveAppLaunchOptions(Number(steamAppIdStr));
      const fallbackOpts = live.hasLive ? live.launchOptions : (selectedGame.launch_options || "");
      const res = await getLsfgGameStatus(
        steamAppIdStr,
        selectedGame.name,
        fallbackOpts,
        live.hasLive,
        selectedGame.source || ""
      );
      if (res?.status === "success") {
        setLinked(Boolean(res.linked));
        if (typeof res.lsfg_script_exists === "boolean") {
          setScriptExists(res.lsfg_script_exists);
        }
      }
    } catch (err) {
      console.error("[LSFG-VK] Failed to check link status:", err);
    } finally {
      setStatusLoading(false);
    }
  }, [steamAppIdStr, selectedGame]);

  useEffect(() => {
    setFeedback(null);
    void refreshStatus();
  }, [appIdStr, refreshStatus]);

  if (!selectedGame) {
    return null;
  }

  const handleToggleLink = async () => {
    if (!selectedGame || busy || statusLoading) return;
    setBusy(true);
    setFeedback(null);

    try {
      const numAppId = Number(steamAppIdStr);
      const live = await readLiveAppLaunchOptions(numAppId);
      const currentOpts = live.hasLive ? live.launchOptions : (selectedGame.launch_options || "");

      if (!linked) {
        const res = await linkGameLsfg(
          steamAppIdStr,
          selectedGame.name,
          currentOpts,
          live.hasLive,
          selectedGame.source || ""
        );
        if (res?.status !== "success") {
          throw new Error(res?.message || t("LSFG_VK_LINK_ERROR", "Error al vincular con Decky LSFG VK."));
        }
        const nextOpts = res.launch_options ?? "";
        writeAppLaunchOptions(numAppId, nextOpts);
        onLaunchOptionsUpdated?.(appIdStr, nextOpts);
        setLinked(true);
        if (typeof res.lsfg_script_exists === "boolean") {
          setScriptExists(res.lsfg_script_exists);
        }

        const msg = t(
          "LSFG_VK_LINKED_MSG",
          "{name} vinculado con Decky LSFG VK."
        ).replace("{name}", selectedGame.name);
        setFeedback({ text: msg, isError: false });
        toaster.toast({ title: "Decky LSFG VK", body: msg });
      } else {
        const res = await unlinkGameLsfg(
          steamAppIdStr,
          selectedGame.name,
          currentOpts,
          live.hasLive,
          selectedGame.source || ""
        );
        if (res?.status !== "success") {
          throw new Error(res?.message || t("LSFG_VK_UNLINK_ERROR", "Error al desvincular de Decky LSFG VK."));
        }
        const restoredOpts = res.launch_options ?? "";
        writeAppLaunchOptions(numAppId, restoredOpts);
        onLaunchOptionsUpdated?.(appIdStr, restoredOpts);
        setLinked(false);

        const msg = t(
          "LSFG_VK_UNLINKED_MSG",
          "{name} desvinculado de Decky LSFG VK. Parámetros restaurados."
        ).replace("{name}", selectedGame.name);
        setFeedback({ text: msg, isError: false });
        toaster.toast({ title: "Decky LSFG VK", body: msg });
      }
    } catch (err) {
      const errMsg =
        err instanceof Error
          ? err.message
          : t("LSFG_VK_OP_ERROR", "Error al modificar parámetros de lanzamiento.");
      setFeedback({ text: errMsg, isError: true });
      toaster.toast({ title: "Decky LSFG VK", body: errMsg });
    } finally {
      setBusy(false);
    }
  };

  const buttonLabel = busy
    ? linked
      ? t("LSFG_VK_UNLINKING", "Desvinculando...")
      : t("LSFG_VK_LINKING", "Vinculando...")
    : linked
      ? t("LSFG_VK_UNLINK_BUTTON", "¿Desvincular este juego de Decky LSFG VK?")
      : t("LSFG_VK_LINK_BUTTON", "¿Vincular este juego con Decky LSFG VK?");

  return (
    <>
      <PanelSectionRow>
        <Field
          focusable
          highlightOnFocus
          label="Decky LSFG VK"
          description={
            !scriptExists
              ? `${selectedGame.name} — ${t("LSFG_VK_SCRIPT_MISSING", "Aviso: ~/lsfg no detectado")}`
              : selectedGame.name
          }
        >
          {statusLoading ? (
            <span style={{ color: "#9ca3af" }}>
              {t("OPTISCALER_LOADING", "Cargando...")}
            </span>
          ) : linked ? (
            <span style={{ color: "#3fb950", fontWeight: 600 }}>
              {t("LSFG_VK_STATUS_LINKED", "Vinculado")}
            </span>
          ) : (
            <span style={{ color: "#9ca3af" }}>
              {t("LSFG_VK_STATUS_UNLINKED", "No vinculado")}
            </span>
          )}
        </Field>
      </PanelSectionRow>

      <PanelSectionRow>
        <ButtonItem
          layout="below"
          disabled={busy || statusLoading}
          onClick={() => void handleToggleLink()}
        >
          {buttonLabel}
        </ButtonItem>
      </PanelSectionRow>

      {feedback && (
        <PanelSectionRow>
          <div
            style={{
              fontSize: "12px",
              padding: "6px 8px",
              borderRadius: "6px",
              backgroundColor: feedback.isError
                ? "rgba(239, 68, 68, 0.14)"
                : "rgba(63, 185, 80, 0.14)",
              color: feedback.isError ? "#fca5a5" : "#86efac",
              wordBreak: "break-word",
            }}
          >
            {feedback.text}
          </div>
        </PanelSectionRow>
      )}
    </>
  );
}
