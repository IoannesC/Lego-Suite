import { useCallback, useEffect, useMemo, useState } from "react";
import { ButtonItem, DropdownItem, Field, PanelSectionRow } from "@decky/ui";
import { toaster } from "@decky/api";
import {
  fetchInstalledGamesCached,
  getCachedInstalledGamesSync,
  subscribeInstalledGamesCache,
  getGameStatus,
  patchGame,
  unpatchGame,
} from "../api";
import { getFsr4VariantOptions } from "../utils/constants";
import t from "../../i18n/i18n";

// ─── SteamClient helpers ─────────────────────────────────────────────────────

const getAppLaunchOptions = (appId: number): Promise<string> =>
  new Promise((resolve, reject) => {
    if (typeof SteamClient === "undefined" || !SteamClient?.Apps?.RegisterForAppDetails) {
      resolve("");
      return;
    }
    let settled = false;
    let unregister = () => {};
    const timeout = window.setTimeout(() => {
      if (settled) return;
      settled = true;
      unregister();
      reject(new Error("Timed out reading launch options."));
    }, 5000);
    const registration = SteamClient.Apps.RegisterForAppDetails(
      appId,
      (details: { strLaunchOptions?: string }) => {
        if (settled) return;
        settled = true;
        window.clearTimeout(timeout);
        unregister();
        resolve(details?.strLaunchOptions ?? "");
      }
    );
    unregister = registration.unregister;
  });

const setAppLaunchOptions = (appId: number, options: string): void => {
  if (typeof SteamClient !== "undefined" && SteamClient?.Apps?.SetAppLaunchOptions) {
    SteamClient.Apps.SetAppLaunchOptions(appId, options);
  }
};

// ─── Types ───────────────────────────────────────────────────────────────────

type GameEntry = { appid: string; launcher_appid?: string; name: string; install_found?: boolean };

type GameStatus = {
  status: "success" | "error";
  message?: string;
  install_found?: boolean;
  patched?: boolean;
  dll_name?: string | null;
  target_dir?: string | null;
  patched_at?: string | null;
  optiscaler_version?: string | null;
  fsr4_variant?: string | null;
  fsr4_variant_label?: string | null;
  fsr4_upscaler_sha256?: string | null;
};

// ─── Module-level state persistence ──────────────────────────────────────────

let lastSelectedAppId = "";

// ─── Component ───────────────────────────────────────────────────────────────

interface SteamGamePatcherProps {
  dllName: string;
  fsr4Variant: string;
  defaultAppId?: string;
}

function toGameEntries(list: { appid: string | number; launcher_appid?: string; name: string; install_found?: boolean }[]): GameEntry[] {
  return list.map((g) => ({
    appid: String(g.appid),
    launcher_appid: g.launcher_appid,
    name: g.name,
    install_found: g.install_found,
  }));
}

export function SteamGamePatcher({ dllName, fsr4Variant, defaultAppId = "" }: SteamGamePatcherProps) {
  const initialCached = getCachedInstalledGamesSync();
  const [games, setGames] = useState<GameEntry[]>(() =>
    initialCached ? toGameEntries(initialCached) : []
  );
  const [gamesLoading, setGamesLoading] = useState<boolean>(() => !initialCached);
  const [selectedAppId, setSelectedAppId] = useState<string>(() => {
    const candidate = defaultAppId || lastSelectedAppId;
    if (candidate) return candidate;
    if (initialCached && initialCached.length > 0) return String(initialCached[0].appid);
    return "";
  });
  const [gameStatus, setGameStatus] = useState<GameStatus | null>(null);
  const [statusLoading, setStatusLoading] = useState(false);
  const [busyAction, setBusyAction] = useState<"patch" | "unpatch" | null>(null);
  const [resultMessage, setResultMessage] = useState<string>("");

  useEffect(() => {
    if (defaultAppId) {
      lastSelectedAppId = defaultAppId;
      setSelectedAppId(defaultAppId);
    }
  }, [defaultAppId]);

  // ── Data loaders ───────────────────────────────────────────────────────────

  const applyGameEntries = useCallback((gameList: GameEntry[]) => {
    setGames(gameList);
    if (!gameList.length) {
      lastSelectedAppId = "";
      setSelectedAppId("");
      return;
    }
    setSelectedAppId((current) => {
      const valid =
        current && gameList.some((g) => g.appid === current) ? current : gameList[0].appid;
      lastSelectedAppId = valid;
      return valid;
    });
  }, []);

  const loadGames = useCallback(async () => {
    const syncCache = getCachedInstalledGamesSync();
    if (syncCache) {
      applyGameEntries(toGameEntries(syncCache));
      setGamesLoading(false);
      return;
    }
    setGamesLoading(true);
    try {
      const result = await fetchInstalledGamesCached(false);
      if (result.status !== "success") throw new Error(result.message || "Failed to load games.");
      applyGameEntries(toGameEntries(result.games));
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to load games.";
      toaster.toast({ title: "LeGO Suite", body: msg });
    } finally {
      setGamesLoading(false);
    }
  }, [applyGameEntries]);

  useEffect(() => {
    const unsubscribe = subscribeInstalledGamesCache((updatedCache) => {
      applyGameEntries(toGameEntries(updatedCache.all));
      setGamesLoading(false);
    });
    return unsubscribe;
  }, [applyGameEntries]);

  const loadStatus = useCallback(async (appid: string) => {
    if (!appid) {
      setGameStatus(null);
      return;
    }
    setStatusLoading(true);
    try {
      const result = await getGameStatus(appid);
      setGameStatus(result as GameStatus);
    } catch (err) {
      setGameStatus({
        status: "error",
        message: err instanceof Error ? err.message : "Failed to load status.",
      });
    } finally {
      setStatusLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadGames();
  }, [loadGames]);

  useEffect(() => {
    if (!selectedAppId) {
      setGameStatus(null);
      return;
    }
    void loadStatus(selectedAppId);
  }, [selectedAppId, loadStatus]);

  // ── Derived state ──────────────────────────────────────────────────────────

  const selectedGame = useMemo(
    () => games.find((g) => g.appid === selectedAppId) ?? null,
    [games, selectedAppId]
  );

  const selectedVariantLabel = useMemo(
    () => getFsr4VariantOptions().find((option) => option.value === fsr4Variant)?.label ?? fsr4Variant,
    [fsr4Variant]
  );

  const patchedVariantLabel = useMemo(
    () =>
      (gameStatus?.fsr4_variant &&
        getFsr4VariantOptions().find((option) => option.value === gameStatus.fsr4_variant)?.label) ||
      gameStatus?.fsr4_variant_label ||
      null,
    [gameStatus?.fsr4_variant, gameStatus?.fsr4_variant_label]
  );

  const isPatchedWithDifferentDll = Boolean(
    gameStatus?.patched && gameStatus?.dll_name && gameStatus.dll_name !== dllName
  );
  const isPatchedWithDifferentVariant = Boolean(
    gameStatus?.patched && gameStatus?.fsr4_variant && gameStatus.fsr4_variant !== fsr4Variant
  );

  const canPatch = Boolean(selectedGame && gameStatus?.install_found && !busyAction);
  const canUnpatch = Boolean(selectedGame && gameStatus?.patched && !busyAction);

  const patchButtonLabel = useMemo(() => {
    if (busyAction === "patch") return t("OPTISCALER_PATCHING", "Patching...");
    if (!selectedGame) return t("OPTISCALER_PATCH_THIS_GAME", "Patch this game");
    if (!gameStatus?.install_found) return t("OPTISCALER_INSTALL_NOT_FOUND", "Install not found");
    if (isPatchedWithDifferentDll) return `${t("OPTISCALER_SWITCH_TO", "Switch to")} ${dllName}`;
    if (isPatchedWithDifferentVariant) return `${t("OPTISCALER_SWITCH_TO", "Switch to")} ${selectedVariantLabel}`;
    if (gameStatus?.patched) return `${t("OPTISCALER_REINSTALL", "Reinstall")} (${dllName})`;
    return `${t("OPTISCALER_PATCH_WITH", "Patch with")} ${dllName}`;
  }, [busyAction, dllName, gameStatus, isPatchedWithDifferentDll, isPatchedWithDifferentVariant, selectedGame, selectedVariantLabel]);

  // ── Actions ────────────────────────────────────────────────────────────────

  const handlePatch = useCallback(async () => {
    if (!selectedGame || !selectedAppId || busyAction) return;
    setBusyAction("patch");
    setResultMessage("");
    try {
      const steamTargetAppId = Number(selectedGame.launcher_appid || selectedAppId);
      let currentLaunchOptions = "";
      if (steamTargetAppId) {
        try {
          currentLaunchOptions = await getAppLaunchOptions(steamTargetAppId);
        } catch {
          // non-fatal: proceed without current launch options
        }
      }
      const result = await patchGame(selectedAppId, dllName, currentLaunchOptions, fsr4Variant);
      if (result.status !== "success") throw new Error(result.message || "Patch failed.");
      if (steamTargetAppId) {
        setAppLaunchOptions(steamTargetAppId, result.launch_options || "");
      }
      const msg = result.message || `Patched ${selectedGame.name}.`;
      setResultMessage(msg);
      toaster.toast({ title: "LeGO Suite", body: msg });
      await loadStatus(selectedAppId);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Patch failed.";
      setResultMessage(`Error: ${msg}`);
      toaster.toast({ title: "LeGO Suite", body: msg });
    } finally {
      setBusyAction(null);
    }
  }, [busyAction, dllName, fsr4Variant, loadStatus, selectedAppId, selectedGame]);

  const handleUnpatch = useCallback(async () => {
    if (!selectedGame || !selectedAppId || busyAction) return;
    setBusyAction("unpatch");
    setResultMessage("");
    try {
      const steamTargetAppId = Number(selectedGame.launcher_appid || selectedAppId);
      const result = await unpatchGame(selectedAppId);
      if (result.status !== "success") throw new Error(result.message || "Unpatch failed.");
      if (steamTargetAppId) {
        setAppLaunchOptions(steamTargetAppId, result.launch_options || "");
      }
      const msg = result.message || `Unpatched ${selectedGame.name}.`;
      setResultMessage(msg);
      toaster.toast({ title: "LeGO Suite", body: msg });
      await loadStatus(selectedAppId);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Unpatch failed.";
      setResultMessage(`Error: ${msg}`);
      toaster.toast({ title: "LeGO Suite", body: msg });
    } finally {
      setBusyAction(null);
    }
  }, [busyAction, loadStatus, selectedAppId, selectedGame]);

  // ── Status display ─────────────────────────────────────────────────────────

  const statusDisplay = useMemo(() => {
    if (!selectedGame) return { text: "—", color: undefined as string | undefined };
    if (statusLoading) return { text: t("OPTISCALER_LOADING", "Loading..."), color: undefined };
    if (!gameStatus || gameStatus.status === "error")
      return { text: gameStatus?.message || "—", color: undefined };
    if (!gameStatus.install_found) return { text: t("OPTISCALER_INSTALL_NOT_FOUND", "Install not found"), color: "#ffd866" };
    if (!gameStatus.patched) return { text: t("OPTISCALER_NOT_PATCHED", "Not patched"), color: undefined };
    const dllLabel = gameStatus.dll_name || t("OPTISCALER_UNKNOWN", "unknown");
    if (isPatchedWithDifferentDll || isPatchedWithDifferentVariant)
      return { text: `${t("OPTISCALER_PATCHED", "Patched")} (${dllLabel}) — ${t("OPTISCALER_SWITCH_AVAILABLE", "switch available")}`, color: "#ffd866" };
    return { text: `${t("OPTISCALER_PATCHED", "Patched")} (${dllLabel})`, color: "#3fb950" };
  }, [gameStatus, isPatchedWithDifferentDll, isPatchedWithDifferentVariant, selectedGame, statusLoading]);

  const focusableFieldProps = { focusable: true, highlightOnFocus: true } as const;

  // ── Render ─────────────────────────────────────────────────────────────────

  return (
    <>
      <PanelSectionRow>
        <DropdownItem
          layout="below"
          label={t("OPTISCALER_GAMES", "Games")}
          menuLabel={t("OPTISCALER_SELECT_A_GAME", "Select a game")}
          strDefaultLabel={gamesLoading ? t("OPTISCALER_LOADING_GAMES", "Loading games...") : t("OPTISCALER_CHOOSE_A_GAME", "Choose a game")}
          disabled={gamesLoading || games.length === 0}
          selectedOption={selectedAppId}
          rgOptions={games.map((g) => ({
            data: g.appid,
            label: g.install_found === false ? `${g.name} ${t("OPTISCALER_NOT_INSTALLED", "(not installed)")}` : g.name,
          }))}
          onChange={(option) => {
            const next = String(option.data);
            lastSelectedAppId = next;
            setSelectedAppId(next);
            setResultMessage("");
          }}
        />
      </PanelSectionRow>

      {selectedGame && (
        <>
          <PanelSectionRow>
            <Field {...focusableFieldProps} label={t("OPTISCALER_PATCH_STATUS", "Patch status")}>
              {statusDisplay.color ? (
                <span style={{ color: statusDisplay.color, fontWeight: 600 }}>
                  {statusDisplay.text}
                </span>
              ) : (
                statusDisplay.text
              )}
            </Field>
          </PanelSectionRow>

          <PanelSectionRow>
            <Field {...focusableFieldProps} label={t("OPTISCALER_FSR4_RUNTIME", "FSR4 runtime")}>
              {gameStatus?.patched
                ? (patchedVariantLabel || t("OPTISCALER_UNKNOWN", "Unknown"))
                : `${t("OPTISCALER_WILL_PATCH_WITH", "Will patch with")} ${selectedVariantLabel}`}
            </Field>
          </PanelSectionRow>

          <PanelSectionRow>
            <ButtonItem layout="below" disabled={!canPatch} onClick={handlePatch}>
              {patchButtonLabel}
            </ButtonItem>
          </PanelSectionRow>

          {canUnpatch && (
            <PanelSectionRow>
              <ButtonItem
                layout="below"
                disabled={busyAction !== null}
                onClick={handleUnpatch}
              >
                {busyAction === "unpatch" ? t("OPTISCALER_UNPATCHING", "Unpatching...") : t("OPTISCALER_UNPATCH_THIS_GAME", "Unpatch this game")}
              </ButtonItem>
            </PanelSectionRow>
          )}

          <PanelSectionRow>
            <ButtonItem
              layout="below"
              disabled={!selectedAppId || busyAction !== null || statusLoading}
              onClick={() => void loadStatus(selectedAppId)}
            >
              {statusLoading ? t("OPTISCALER_REFRESHING", "Refreshing...") : t("OPTISCALER_REFRESH_STATUS", "Refresh status")}
            </ButtonItem>
          </PanelSectionRow>

          {resultMessage && (
            <PanelSectionRow>
              <Field {...focusableFieldProps} label={t("OPTISCALER_RESULT", "Result")}>
                {resultMessage}
              </Field>
            </PanelSectionRow>
          )}
        </>
      )}
    </>
  );
}
