// Common types used throughout the application

export interface ApiResponse {
  status: string;
  message?: string;
  output?: string;
}

export interface GameInfo {
  appid: string | number;
  launcher_appid?: string;
  name: string;
  install_found?: boolean;
  source?: "steam" | "unifideck" | "nonsteamlaunchers" | "non_steam";
  launch_options?: string;
  install_dir?: string;
}

export interface LaunchOptions {
  command: string;
  arguments?: string[];
}

export interface ModInstallationConfig {
  files: string[];
  paths: {
    fgmod: string;
    assets: string;
    bin: string;
  };
}
