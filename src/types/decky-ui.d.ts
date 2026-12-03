import type { CSSProperties } from "react";

declare module "@decky/manifest" {
  const manifest: {
    name: string;
    author: string;
    version: string;
    flags?: string[];
    api_version?: number;
  };
  export default manifest;
}

declare module "@decky/ui" {
  interface ButtonItemProps {
    style?: CSSProperties;
  }
  interface PanelSectionRowProps {
    bottomSeparator?: string;
  }
}
