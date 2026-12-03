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

declare module "*.svg" {
  const content: string;
  export default content;
}

declare module "*.png" {
  const content: string;
  export default content;
}

declare module "*.jpg" {
  const content: string;
  export default content;
}
