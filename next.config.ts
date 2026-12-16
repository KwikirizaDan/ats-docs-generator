import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  serverExternalPackages: ["sql.js", "puppeteer-core", "html-to-docx"],
};

export default nextConfig;
