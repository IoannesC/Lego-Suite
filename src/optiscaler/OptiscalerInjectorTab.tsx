import { FC } from "react";
import { PanelSection, PanelSectionRow, ButtonItem } from "@decky/ui";
import { useState, useEffect } from "react";
import { OptiScalerControls } from "./components";
import {
  InstalledGamesSection,
  getLastSelectedGameInfo,
  updateLastSelectedGameLaunchOptions,
} from "./components/InstalledGamesSection";
import { checkFGModPath } from "./api";
import { safeAsyncOperation } from "./utils";
import { TIMEOUTS, DEFAULT_PROXY_DLL, DEFAULT_FSR4_VARIANT, FSR4_VARIANT_OPTIONS } from "./utils/constants";
import { GameInfo } from "./types/index";
import t from "../i18n/i18n";

type FgmodInfo = {
  exists: boolean;
  version?: string | null;
  selected_fsr4_variant?: string | null;
  selected_fsr4_variant_label?: string | null;
  install_manifest_present?: boolean;
};

let lastDllName: string = DEFAULT_PROXY_DLL;
let lastFsr4Variant: string = DEFAULT_FSR4_VARIANT;
let lastFsr4VariantUserSet: boolean = false;
let lastShowOptions: boolean = false;
let lastSelectedAppId: string = "";
let lastPathExists: boolean | null = null;
let lastFgmodInfo: FgmodInfo | null = null;

const isKnownFsr4Variant = (variant?: string | null): variant is string =>
  Boolean(variant && FSR4_VARIANT_OPTIONS.some((o) => o.value === variant));

export function primeOptiscalerFgmodStatus(info: FgmodInfo): void {
  lastFgmodInfo = info;
  lastPathExists = info.exists;
  if (!lastFsr4VariantUserSet && isKnownFsr4Variant(info.selected_fsr4_variant)) {
    lastFsr4Variant = info.selected_fsr4_variant;
  }
}

export const OptiscalerInjectorTab: FC = () => {
  const [pathExists, setPathExistsState] = useState<boolean | null>(() => lastPathExists);
  const [fgmodInfo, setFgmodInfoState] = useState<FgmodInfo | null>(() => lastFgmodInfo);
  const [dllName, setDllNameState] = useState<string>(() => lastDllName);
  const [fsr4Variant, setFsr4VariantState] = useState<string>(() => lastFsr4Variant);
  const [showOptions, setShowOptionsState] = useState<boolean>(() => lastShowOptions);
  const [selectedAppId, setSelectedAppIdState] = useState<string>(() => lastSelectedAppId);
  const [selectedGame, setSelectedGameState] = useState<GameInfo | null>(() => getLastSelectedGameInfo());

  const setPathExists = (exists: boolean | null) => {
    lastPathExists = exists;
    setPathExistsState((prev) => (prev === exists ? prev : exists));
  };

  const setDllName = (dll: string) => {
    lastDllName = dll;
    setDllNameState(dll);
  };

  const setFsr4Variant = (variant: string) => {
    lastFsr4VariantUserSet = true;
    lastFsr4Variant = variant;
    setFsr4VariantState(variant);
  };

  const handleSelectGame = (appid: string, game?: GameInfo | null) => {
    lastSelectedAppId = appid;
    setSelectedAppIdState(appid);
    setSelectedGameState(game ?? null);
  };

  const handleLaunchOptionsUpdated = (appid: string, newOptions: string) => {
    updateLastSelectedGameLaunchOptions(appid, newOptions);
    setSelectedGameState((prev) =>
      prev && String(prev.appid) === String(appid)
        ? { ...prev, launch_options: newOptions }
        : prev
    );
  };

  const toggleShowOptions = () => {
    setShowOptionsState((prev) => {
      const next = !prev;
      lastShowOptions = next;
      return next;
    });
  };

  useEffect(() => {
    const checkPath = async () => {
      const result = await safeAsyncOperation(
        async () => await checkFGModPath(),
        'OptiscalerInjectorTab -> checkPath'
      );
      if (result) {
        setFgmodInfoState((prev) => {
          if (prev && JSON.stringify(prev) === JSON.stringify(result)) return prev;
          lastFgmodInfo = result;
          return result;
        });
        if (!lastFsr4VariantUserSet && isKnownFsr4Variant(result.selected_fsr4_variant)) {
          lastFsr4Variant = result.selected_fsr4_variant;
          setFsr4VariantState((prev) =>
            prev === result.selected_fsr4_variant ? prev : result.selected_fsr4_variant!
          );
        }
        setPathExists(result.exists);
      }
    };
    
    checkPath(); // Initial check
    const intervalId = setInterval(checkPath, TIMEOUTS.pathCheck); // Check every 3 seconds
    return () => clearInterval(intervalId); // Cleanup interval on component unmount
  }, []);

  return (
    <>
      {pathExists === true ? (
        <>
          <InstalledGamesSection
            dllName={dllName}
            fsr4Variant={fsr4Variant}
            onSelectGame={handleSelectGame}
          />
          <PanelSection>
            <PanelSectionRow>
              <ButtonItem
                layout="below"
                onClick={toggleShowOptions}
              >
                {showOptions ? t("OPTISCALER_OPTIONS_OPEN", "Options ▾") : t("OPTISCALER_OPTIONS_CLOSED", "Options ▸")}
              </ButtonItem>
            </PanelSectionRow>
          </PanelSection>
          {showOptions ? (
            <OptiScalerControls
              pathExists={pathExists}
              setPathExists={setPathExists}
              fgmodInfo={fgmodInfo}
              dllName={dllName}
              setDllName={setDllName}
              fsr4Variant={fsr4Variant}
              setFsr4Variant={setFsr4Variant}
              defaultAppId={selectedAppId}
              selectedGame={selectedGame}
              onLaunchOptionsUpdated={handleLaunchOptionsUpdated}
            />
          ) : null}
        </>
      ) : (
        <OptiScalerControls
          pathExists={pathExists}
          setPathExists={setPathExists}
          fgmodInfo={fgmodInfo}
          dllName={dllName}
          setDllName={setDllName}
          fsr4Variant={fsr4Variant}
          setFsr4Variant={setFsr4Variant}
        />
      )}
    </>
  );
};

export default OptiscalerInjectorTab;
