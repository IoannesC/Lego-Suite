import { useState, useEffect, useMemo, useCallback } from "react";
import { PanelSection, PanelSectionRow, ButtonItem, DropdownItem, ConfirmModal, showModal } from "@decky/ui";
import {
  CategorizedInstalledGames,
  fetchInstalledGamesCached,
  getCachedCategorizedGamesSync,
  subscribeInstalledGamesCache,
  updateCachedGameLaunchOptions,
  logError,
  runManualPatch,
  runManualUnpatch,
} from "../api";
import { safeAsyncOperation } from "../utils";
import { STYLES } from "../utils/constants";
import { GameInfo } from "../types/index";
import { readLiveAppLaunchOptions } from "./LsfgVkLinkSection";
import t from "../../i18n/i18n";

let lastSelectedGame: GameInfo | null = null;

export function getLastSelectedGameInfo(): GameInfo | null {
  return lastSelectedGame;
}

export function updateLastSelectedGameLaunchOptions(appid: string, launchOptions: string): void {
  if (lastSelectedGame && String(lastSelectedGame.appid) === String(appid)) {
    lastSelectedGame = { ...lastSelectedGame, launch_options: launchOptions };
  }
  updateCachedGameLaunchOptions(appid, launchOptions);
}

interface InstalledGamesSectionProps {
  dllName?: string;
  fsr4Variant?: string;
  onSelectGame?: (appid: string, game?: GameInfo | null) => void;
}

const EMPTY_CATEGORIZED: CategorizedInstalledGames = {
  all: [],
  steam: [],
  unifideck: [],
  nonsteamlaunchers: [],
  non_steam: [],
};

export function InstalledGamesSection({ dllName = "dxgi.dll", fsr4Variant = "", onSelectGame }: InstalledGamesSectionProps) {
  const [categorized, setCategorized] = useState<CategorizedInstalledGames>(
    () => getCachedCategorizedGamesSync() ?? EMPTY_CATEGORIZED
  );
  const [refreshingGames, setRefreshingGames] = useState<boolean>(false);
  const [selectedGame, setSelectedGame] = useState<GameInfo | null>(() => lastSelectedGame);
  const [result, setResult] = useState<string>('');

  const applyCategorized = useCallback(
    (nextCache: CategorizedInstalledGames) => {
      setCategorized(nextCache);
      if (lastSelectedGame) {
        const refreshed =
          nextCache.all.find((g) => String(g.appid) === String(lastSelectedGame?.appid)) ||
          lastSelectedGame;
        lastSelectedGame = refreshed;
        setSelectedGame(refreshed);
        onSelectGame?.(String(refreshed.appid), refreshed);
      }
    },
    [onSelectGame]
  );

  const loadGames = useCallback(
    async (forceRefresh = false) => {
      if (forceRefresh) {
        setRefreshingGames(true);
      }
      try {
        const response = await safeAsyncOperation(
          async () => await fetchInstalledGamesCached(forceRefresh),
          "fetchGames"
        );

        if (response?.status === "success" && response.categorized) {
          applyCategorized(response.categorized);
        } else if (response) {
          logError("fetchGames: " + JSON.stringify(response));
          console.error("fetchGames: " + JSON.stringify(response));
        }
      } finally {
        if (forceRefresh) {
          setRefreshingGames(false);
        }
      }
    },
    [applyCategorized]
  );

  useEffect(() => {
    const unsubscribe = subscribeInstalledGamesCache((updatedCache) => {
      applyCategorized(updatedCache);
    });
    if (!getCachedCategorizedGamesSync()) {
      void loadGames(false);
    }
    return unsubscribe;
  }, [applyCategorized, loadGames]);

  const handlePatchClick = async () => {
    if (!selectedGame) return;

    // Show confirmation modal
    showModal(
      <ConfirmModal 
        strTitle={`${t("OPTISCALER_ENABLE_FG_FOR", "Enable Frame Generation for")} ${selectedGame.name}?`}
        strDescription={t(
          "OPTISCALER_ENABLE_FG_MODAL_DESC",
          "Important: This plugin does not automatically unpatch games when uninstalled. If you uninstall this plugin or experience game issues, use the 'Disable Frame Generation' option or verify game file integrity through Steam."
        )}
        strOKButtonText={t("OPTISCALER_ENABLE_FG", "Enable Frame Generation")}
        strCancelButtonText={t("OPTISCALER_CANCEL", "Cancel")}
        onOK={async () => {
          try {
            const steamTargetAppId = Number(selectedGame.launcher_appid || selectedGame.appid);
            const live = steamTargetAppId
              ? await readLiveAppLaunchOptions(steamTargetAppId)
              : { hasLive: false, launchOptions: "" };
            const baseLaunchOptions =
              live.hasLive && (live.launchOptions || (selectedGame.source !== "unifideck" && selectedGame.source !== "nonsteamlaunchers"))
                ? live.launchOptions
                : (selectedGame.launch_options || "");
            if (selectedGame.source === "unifideck") {
              let effectiveDll = dllName;
              if (selectedGame.install_dir) {
                const patchRes = await runManualPatch(selectedGame.install_dir, dllName, fsr4Variant);
                if ((patchRes as { dll_name?: string })?.dll_name) {
                  effectiveDll = String((patchRes as { dll_name?: string }).dll_name);
                }
              }
              const cleanOptions = baseLaunchOptions
                .replace(/~\/fgmod\/fgmod(?:-uninstaller\.sh)?\s+%COMMAND%\s*/gi, "")
                .replace(/\s*WINEDLLOVERRIDES="[^"]*"/g, "")
                .trim();
              const dllStem = effectiveDll.replace(/\.dll$/i, "");
              const overrideFlag = effectiveDll.toLowerCase().endsWith(".dll")
                ? `WINEDLLOVERRIDES="${dllStem}=n,b"`
                : "";
              const newOptions = overrideFlag ? `${cleanOptions} ${overrideFlag}`.trim() : cleanOptions;
              await SteamClient.Apps.SetAppLaunchOptions(Number(selectedGame.appid), newOptions);
              updateLastSelectedGameLaunchOptions(String(selectedGame.appid), newOptions);
              setSelectedGame(prev => prev ? { ...prev, launch_options: newOptions } : prev);
              setResult(t("OPTISCALER_FG_ENABLED_MSG", "Frame generation enabled for {name}. Launch the game, enable DLSS in graphics settings, then press Insert to access OptiScaler options.").replace("{name}", `${selectedGame.name} (${effectiveDll})`));
            } else if (selectedGame.source === "nonsteamlaunchers") {
              let effectiveDll = dllName;
              if (selectedGame.install_dir) {
                const patchRes = await runManualPatch(selectedGame.install_dir, dllName, fsr4Variant);
                if ((patchRes as { dll_name?: string })?.dll_name) {
                  effectiveDll = String((patchRes as { dll_name?: string }).dll_name);
                }
              }
              const cleanOptions = baseLaunchOptions
                .replace(/~\/fgmod\/fgmod(?:-uninstaller\.sh)?\s+%COMMAND%\s*/gi, "")
                .replace(/\s*WINEDLLOVERRIDES="[^"]*"\s*/g, " ")
                .replace(/\s*WINEDLLOVERRIDES=\S+\s*/g, " ")
                .trim();
              const dllStem = effectiveDll.replace(/\.dll$/i, "");
              const overrideFlag = effectiveDll.toLowerCase().endsWith(".dll")
                ? `WINEDLLOVERRIDES="${dllStem}=n,b"`
                : "";
              const newOptions = overrideFlag ? `${overrideFlag} ${cleanOptions}`.trim() : cleanOptions;
              if (steamTargetAppId) {
                await SteamClient.Apps.SetAppLaunchOptions(steamTargetAppId, newOptions);
              }
              updateLastSelectedGameLaunchOptions(String(selectedGame.appid), newOptions);
              setSelectedGame(prev => prev ? { ...prev, launch_options: newOptions } : prev);
              setResult(t("OPTISCALER_FG_ENABLED_MSG", "Frame generation enabled for {name}. Launch the game, enable DLSS in graphics settings, then press Insert to access OptiScaler options.").replace("{name}", `${selectedGame.name} (${effectiveDll})`));
            } else {
              const hasLsfg = /(?:~|\$HOME|\/home\/[^/\s]+)\/\.?lsfg(?=\s|$)/i.test(baseLaunchOptions);
              const nextSteamOpts = hasLsfg ? "~/lsfg ~/fgmod/fgmod %COMMAND%" : "~/fgmod/fgmod %COMMAND%";
              await SteamClient.Apps.SetAppLaunchOptions(Number(selectedGame.appid), nextSteamOpts);
              updateLastSelectedGameLaunchOptions(String(selectedGame.appid), nextSteamOpts);
              setSelectedGame(prev => prev ? { ...prev, launch_options: nextSteamOpts } : prev);
              setResult(t("OPTISCALER_FG_ENABLED_MSG", "Frame generation enabled for {name}. Launch the game, enable DLSS in graphics settings, then press Insert to access OptiScaler options.").replace("{name}", selectedGame.name));
            }
          } catch (error) {
            logError('handlePatchClick: ' + String(error));
            setResult(error instanceof Error ? `Error: ${error.message}` : t("OPTISCALER_ERROR_ENABLING", "Error enabling frame generation"));
          }
        }}
      />
    );
  };

  const handleUnpatchClick = async () => {
    if (!selectedGame) return;

    try {
      const steamTargetAppId = Number(selectedGame.launcher_appid || selectedGame.appid);
      const live = steamTargetAppId
        ? await readLiveAppLaunchOptions(steamTargetAppId)
        : { hasLive: false, launchOptions: "" };
      const baseLaunchOptions =
        live.hasLive && (live.launchOptions || (selectedGame.source !== "unifideck" && selectedGame.source !== "nonsteamlaunchers"))
          ? live.launchOptions
          : (selectedGame.launch_options || "");
      if (selectedGame.source === "unifideck") {
        if (selectedGame.install_dir) {
          await runManualUnpatch(selectedGame.install_dir);
        }
        const cleanOptions = baseLaunchOptions
          .replace(/~\/fgmod\/fgmod(?:-uninstaller\.sh)?\s+%COMMAND%\s*/gi, "")
          .replace(/\s*WINEDLLOVERRIDES="[^"]*"/g, "")
          .trim();
        await SteamClient.Apps.SetAppLaunchOptions(Number(selectedGame.appid), cleanOptions);
        updateLastSelectedGameLaunchOptions(String(selectedGame.appid), cleanOptions);
        setSelectedGame(prev => prev ? { ...prev, launch_options: cleanOptions } : prev);
        setResult(t("OPTISCALER_FG_DISABLED_UNIFIDECK_MSG", "Frame generation disabled for {name} (unpatched game folder & preserved Unifideck store token).").replace("{name}", selectedGame.name));
      } else if (selectedGame.source === "nonsteamlaunchers") {
        if (selectedGame.install_dir) {
          await runManualUnpatch(selectedGame.install_dir);
        }
        const cleanOptions = baseLaunchOptions
          .replace(/~\/fgmod\/fgmod(?:-uninstaller\.sh)?\s+%COMMAND%\s*/gi, "")
          .replace(/\s*WINEDLLOVERRIDES="[^"]*"\s*/g, " ")
          .replace(/\s*WINEDLLOVERRIDES=\S+\s*/g, " ")
          .trim();
        if (steamTargetAppId) {
          await SteamClient.Apps.SetAppLaunchOptions(steamTargetAppId, cleanOptions);
        }
        updateLastSelectedGameLaunchOptions(String(selectedGame.appid), cleanOptions);
        setSelectedGame(prev => prev ? { ...prev, launch_options: cleanOptions } : prev);
        setResult(t("OPTISCALER_FG_DISABLED_NSL_MSG", "Frame generation disabled for {name} (unpatched game folder & preserved NonSteamLaunchers launch options).").replace("{name}", selectedGame.name));
      } else {
        const hasLsfg = /(?:~|\$HOME|\/home\/[^/\s]+)\/\.?lsfg(?=\s|$)/i.test(baseLaunchOptions);
        const nextUnpatchOpts = hasLsfg ? "~/lsfg ~/fgmod/fgmod-uninstaller.sh %COMMAND%" : "~/fgmod/fgmod-uninstaller.sh %COMMAND%";
        await SteamClient.Apps.SetAppLaunchOptions(Number(selectedGame.appid), nextUnpatchOpts);
        updateLastSelectedGameLaunchOptions(String(selectedGame.appid), nextUnpatchOpts);
        setSelectedGame(prev => prev ? { ...prev, launch_options: nextUnpatchOpts } : prev);
        setResult(t("OPTISCALER_FG_DISABLED_STEAM_MSG", "Frame generation will be disabled on next launch of {name}.").replace("{name}", selectedGame.name));
      }
    } catch (error) {
      logError('handleUnpatchClick: ' + String(error));
      setResult(error instanceof Error ? `Error: ${error.message}` : t("OPTISCALER_ERROR_DISABLING", "Error disabling frame generation"));
    }
  };

  const steamGames = categorized.steam;
  const unifideckGames = categorized.unifideck;
  const nonSteamLaunchersGames = categorized.nonsteamlaunchers;
  const nonSteamGames = categorized.non_steam;

  const noneOption = useMemo(
    () => ({ data: "", label: t("OPTISCALER_NONE", "None") }),
    []
  );

  const steamOptions = useMemo(
    () => [noneOption, ...steamGames.map(game => ({ data: String(game.appid), label: game.name }))],
    [steamGames, noneOption]
  );
  const unifideckOptions = useMemo(
    () => [noneOption, ...unifideckGames.map(game => ({ data: String(game.appid), label: game.name }))],
    [unifideckGames, noneOption]
  );
  const nonSteamLaunchersOptions = useMemo(
    () => [noneOption, ...nonSteamLaunchersGames.map(game => ({ data: String(game.appid), label: game.name }))],
    [nonSteamLaunchersGames, noneOption]
  );
  const nonSteamOptions = useMemo(
    () => [noneOption, ...nonSteamGames.map(game => ({ data: String(game.appid), label: game.name }))],
    [nonSteamGames, noneOption]
  );

  const selectedSteamId =
    selectedGame && selectedGame.source !== "unifideck" && selectedGame.source !== "nonsteamlaunchers" && selectedGame.source !== "non_steam"
      ? String(selectedGame.appid)
      : undefined;
  const selectedUnifideckId =
    selectedGame?.source === "unifideck" ? String(selectedGame.appid) : undefined;
  const selectedNonSteamLaunchersId =
    selectedGame?.source === "nonsteamlaunchers" ? String(selectedGame.appid) : undefined;
  const selectedNonSteamId =
    selectedGame?.source === "non_steam" ? String(selectedGame.appid) : undefined;

  const handleSelectFromList = (list: GameInfo[], optionData: string) => {
    if (!optionData) {
      lastSelectedGame = null;
      setSelectedGame(null);
      onSelectGame?.("", null);
      setResult('');
      return;
    }
    const game = list.find(g => String(g.appid) === String(optionData)) || null;
    lastSelectedGame = game;
    setSelectedGame(game);
    onSelectGame?.(game ? String(game.appid) : "", game);
    setResult('');
  };

  return (
    <PanelSection title={t("OPTISCALER_SELECT_GAME_TITLE", "Select a Game to Patch:")}>
      <PanelSectionRow>
        <DropdownItem
          label={t("OPTISCALER_STEAM_GAMES", "Steam Games")}
          layout="below"
          rgOptions={steamOptions}
          selectedOption={selectedSteamId}
          onChange={(option) => handleSelectFromList(steamGames, String(option.data))}
          strDefaultLabel={t("OPTISCALER_CHOOSE_STEAM_GAME", "Choose a Steam game")}
          menuLabel={t("OPTISCALER_STEAM_GAMES", "Steam Games")}
        />
      </PanelSectionRow>

      <PanelSectionRow>
        <DropdownItem
          label={t("OPTISCALER_UNIFIDECK_GAMES", "Unifideck Games")}
          layout="below"
          rgOptions={unifideckOptions}
          selectedOption={selectedUnifideckId}
          onChange={(option) => handleSelectFromList(unifideckGames, String(option.data))}
          strDefaultLabel={t("OPTISCALER_CHOOSE_UNIFIDECK_GAME", "Choose a Unifideck game")}
          menuLabel={t("OPTISCALER_UNIFIDECK_GAMES", "Unifideck Games")}
        />
      </PanelSectionRow>

      <PanelSectionRow>
        <DropdownItem
          label={t("OPTISCALER_NSL_GAMES", "NonSteamLaunchers Games")}
          layout="below"
          rgOptions={nonSteamLaunchersOptions}
          selectedOption={selectedNonSteamLaunchersId}
          onChange={(option) => handleSelectFromList(nonSteamLaunchersGames, String(option.data))}
          strDefaultLabel={t("OPTISCALER_CHOOSE_NSL_GAME", "Choose a NonSteamLaunchers game")}
          menuLabel={t("OPTISCALER_NSL_GAMES", "NonSteamLaunchers Games")}
        />
      </PanelSectionRow>

      <PanelSectionRow>
        <DropdownItem
          label={t("OPTISCALER_NON_STEAM_GAMES", "Non-Steam Games")}
          layout="below"
          rgOptions={nonSteamOptions}
          selectedOption={selectedNonSteamId}
          onChange={(option) => handleSelectFromList(nonSteamGames, String(option.data))}
          strDefaultLabel={t("OPTISCALER_CHOOSE_NON_STEAM_GAME", "Choose a Non-Steam game")}
          menuLabel={t("OPTISCALER_NON_STEAM_GAMES", "Non-Steam Games")}
        />
      </PanelSectionRow>

      <PanelSectionRow>
        <ButtonItem
          layout="below"
          disabled={refreshingGames}
          onClick={() => void loadGames(true)}
        >
          {refreshingGames
            ? t("OPTISCALER_REFRESHING_GAMES", "Refreshing game lists...")
            : t("OPTISCALER_REFRESH_GAMES", "Refresh game lists")}
        </ButtonItem>
      </PanelSectionRow>

      {result ? (
        <PanelSectionRow>
          <div style={{
            ...STYLES.preWrap,
            ...(result.includes('Error') ? STYLES.statusNotInstalled : STYLES.statusInstalled)
          }}>
            {result}
          </div>
        </PanelSectionRow>
      ) : null}
      
      {selectedGame ? (
        <>
          <PanelSectionRow>
            <ButtonItem
              layout="below"
              onClick={handlePatchClick}
            >
              {t("OPTISCALER_ENABLE_FG", "Enable Frame Generation")}
            </ButtonItem>
          </PanelSectionRow>
          <PanelSectionRow>
            <ButtonItem
              layout="below"
              onClick={handleUnpatchClick}
            >
              {t("OPTISCALER_DISABLE_FG", "Disable Frame Generation")}
            </ButtonItem>
          </PanelSectionRow>
        </>
      ) : null}
    </PanelSection>
  );
}
