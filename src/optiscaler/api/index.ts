import { callable } from "@decky/api";
import { GameInfo } from "../types/index";

export const runInstallFGMod = callable<
  [selected_default_variant?: string],
  {
    status: string;
    message?: string;
    output?: string;
    version?: string;
    selected_default_variant?: string;
    selected_default_variant_label?: string;
  }
>("run_install_fgmod");

export const runUninstallFGMod = callable<
  [],
  { status: string; message?: string; output?: string }
>("run_uninstall_fgmod");

export const setDefaultFsr4Variant = callable<
  [selected_default_variant?: string],
  {
    status: string;
    message?: string;
    output?: string;
    version?: string;
    selected_default_variant?: string;
    selected_default_variant_label?: string;
  }
>("set_default_fsr4_variant");

export const checkFGModPath = callable<
  [],
  {
    exists: boolean;
    version?: string | null;
    selected_fsr4_variant?: string | null;
    selected_fsr4_variant_label?: string | null;
    install_manifest_present?: boolean;
  }
>("check_fgmod_path");

export interface RawInstalledGame {
  appid: string;
  launcher_appid?: string;
  name: string;
  install_found?: boolean;
  source?: "steam" | "unifideck" | "nonsteamlaunchers" | "non_steam";
  launch_options?: string;
  install_dir?: string;
}

export interface ListInstalledGamesResponse {
  status: string;
  message?: string;
  games: RawInstalledGame[];
  cached?: boolean;
  cached_at?: number | null;
}

export const listInstalledGames = callable<
  [force_refresh?: boolean],
  ListInstalledGamesResponse
>("list_installed_games");

export interface CategorizedInstalledGames {
  all: GameInfo[];
  steam: GameInfo[];
  unifideck: GameInfo[];
  nonsteamlaunchers: GameInfo[];
  non_steam: GameInfo[];
}

let cachedCategorizedMemory: CategorizedInstalledGames | null = null;
let inflightInstalledGamesPromise: Promise<ListInstalledGamesResponse> | null = null;
const installedGamesSubscribers = new Set<(cache: CategorizedInstalledGames) => void>();

function buildCategorizedGames(rawGames: RawInstalledGame[]): CategorizedInstalledGames {
  const all = [...rawGames]
    .map((game) => ({
      ...game,
      appid: Number.isNaN(parseInt(String(game.appid), 10))
        ? game.appid
        : parseInt(String(game.appid), 10),
    }))
    .sort((a, b) => a.name.toLowerCase().localeCompare(b.name.toLowerCase()));

  const steam: GameInfo[] = [];
  const unifideck: GameInfo[] = [];
  const nonsteamlaunchers: GameInfo[] = [];
  const non_steam: GameInfo[] = [];

  for (const g of all) {
    if (g.source === "unifideck") {
      unifideck.push(g);
    } else if (g.source === "nonsteamlaunchers") {
      nonsteamlaunchers.push(g);
    } else if (g.source === "non_steam") {
      non_steam.push(g);
    } else {
      steam.push(g);
    }
  }

  return { all, steam, unifideck, nonsteamlaunchers, non_steam };
}

export function getCachedCategorizedGamesSync(): CategorizedInstalledGames | null {
  return cachedCategorizedMemory;
}

export function getCachedInstalledGamesSync(): GameInfo[] | null {
  return cachedCategorizedMemory ? cachedCategorizedMemory.all : null;
}

export function subscribeInstalledGamesCache(
  listener: (cache: CategorizedInstalledGames) => void
): () => void {
  installedGamesSubscribers.add(listener);
  return () => {
    installedGamesSubscribers.delete(listener);
  };
}

export function updateCachedGameLaunchOptions(appid: string, launchOptions: string): void {
  if (!cachedCategorizedMemory) return;
  const updateList = (list: GameInfo[]) =>
    list.map((g) => (String(g.appid) === String(appid) ? { ...g, launch_options: launchOptions } : g));
  cachedCategorizedMemory = {
    all: updateList(cachedCategorizedMemory.all),
    steam: updateList(cachedCategorizedMemory.steam),
    unifideck: updateList(cachedCategorizedMemory.unifideck),
    nonsteamlaunchers: updateList(cachedCategorizedMemory.nonsteamlaunchers),
    non_steam: updateList(cachedCategorizedMemory.non_steam),
  };
  installedGamesSubscribers.forEach((cb) => cb(cachedCategorizedMemory!));
}

export async function fetchInstalledGamesCached(
  forceRefresh = false
): Promise<{
  status: string;
  message?: string;
  games: GameInfo[];
  categorized?: CategorizedInstalledGames;
  cached?: boolean;
}> {
  if (!forceRefresh && cachedCategorizedMemory !== null) {
    return {
      status: "success",
      games: cachedCategorizedMemory.all,
      categorized: cachedCategorizedMemory,
      cached: true,
    };
  }

  if (!forceRefresh && inflightInstalledGamesPromise) {
    const res = await inflightInstalledGamesPromise;
    if (res?.status === "success" && Array.isArray(res.games)) {
      const categorized = buildCategorizedGames(res.games);
      cachedCategorizedMemory = categorized;
      return {
        status: "success",
        games: categorized.all,
        categorized,
        cached: res.cached,
      };
    }
    return { status: res?.status || "error", message: res?.message, games: [] };
  }

  const reqPromise = listInstalledGames(forceRefresh);
  if (!forceRefresh) {
    inflightInstalledGamesPromise = reqPromise;
  }

  try {
    const res = await reqPromise;
    if (res?.status === "success" && Array.isArray(res.games)) {
      const categorized = buildCategorizedGames(res.games);
      cachedCategorizedMemory = categorized;
      installedGamesSubscribers.forEach((cb) => cb(categorized));
      return {
        status: "success",
        games: categorized.all,
        categorized,
        cached: res.cached,
      };
    }
    return { status: res?.status || "error", message: res?.message, games: [] };
  } finally {
    if (inflightInstalledGamesPromise === reqPromise) {
      inflightInstalledGamesPromise = null;
    }
  }
}

export const logError = callable<[string], void>("log_error");

export const getPathDefaults = callable<
  [],
  { home: string; steam_common?: string }
>("get_path_defaults");

export const runManualPatch = callable<
  [string, string, string],
  {
    status: string;
    message?: string;
    output?: string;
    fsr4_variant?: string;
    fsr4_variant_label?: string;
    fsr4_upscaler_sha256?: string;
    optiscaler_version?: string | null;
  }
>("manual_patch_directory");

export const runManualUnpatch = callable<
  [string],
  { status: string; message?: string; output?: string }
>("manual_unpatch_directory");

export const getGameStatus = callable<
  [appid: string],
  {
    status: string;
    message?: string;
    appid?: string;
    name?: string;
    install_found?: boolean;
    patched?: boolean;
    dll_name?: string | null;
    target_dir?: string | null;
    patched_at?: string | null;
    optiscaler_version?: string | null;
    fsr4_variant?: string | null;
    fsr4_variant_label?: string | null;
    fsr4_upscaler_sha256?: string | null;
  }
>("get_game_status");

export const patchGame = callable<
  [appid: string, dll_name: string, current_launch_options: string, fsr4_variant: string],
  {
    status: string;
    message?: string;
    appid?: string;
    name?: string;
    dll_name?: string;
    target_dir?: string;
    launch_options?: string;
    original_launch_options?: string;
    optiscaler_version?: string | null;
    fsr4_variant?: string;
    fsr4_variant_label?: string;
    fsr4_upscaler_sha256?: string;
  }
>("patch_game");

export const unpatchGame = callable<
  [appid: string],
  {
    status: string;
    message?: string;
    appid?: string;
    name?: string;
    launch_options?: string;
  }
>("unpatch_game");

export interface LsfgGameStatusResponse {
  status: string;
  message?: string;
  appid?: string;
  linked?: boolean;
  detected_in_launch_options?: boolean;
  launch_options?: string;
  original_launch_options?: string;
  wrapper?: string;
  lsfg_script_exists?: boolean;
}

export const getLsfgGameStatus = callable<
  [
    appid: string,
    game_name?: string,
    current_launch_options?: string,
    has_live_launch_options?: boolean,
    source?: string,
  ],
  LsfgGameStatusResponse
>("get_lsfg_game_status");

export const linkGameLsfg = callable<
  [
    appid: string,
    game_name?: string,
    current_launch_options?: string,
    has_live_launch_options?: boolean,
    source?: string,
  ],
  LsfgGameStatusResponse
>("link_game_lsfg");

export const unlinkGameLsfg = callable<
  [
    appid: string,
    game_name?: string,
    current_launch_options?: string,
    has_live_launch_options?: boolean,
    source?: string,
  ],
  LsfgGameStatusResponse
>("unlink_game_lsfg");
