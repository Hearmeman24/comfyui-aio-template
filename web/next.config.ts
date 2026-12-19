import type { NextConfig } from "next";

const config: NextConfig = {
  output: "export",
  images: { unoptimized: true },
  trailingSlash: false,
  // Inline an explicit value so the bundler can drop the mock backend from production builds.
  env: { NEXT_PUBLIC_AIO_MOCK: process.env.NEXT_PUBLIC_AIO_MOCK ?? "0" },
};

export default config;
