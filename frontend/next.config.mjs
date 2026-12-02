/** @type {import('next').NextConfig} */
const isGithubPages = process.env.GITHUB_PAGES === "true";
const repoBasePath = process.env.NEXT_PUBLIC_BASE_PATH || (isGithubPages ? "/gemini_stock_analysis" : "");

const nextConfig = {
  reactStrictMode: true,
  ...(isGithubPages
    ? {
        output: "export",
        basePath: repoBasePath,
        assetPrefix: `${repoBasePath}/`,
        trailingSlash: true,
        images: {
          unoptimized: true,
        },
      }
    : {
        async rewrites() {
          const backendUrl = process.env.BACKEND_INTERNAL_URL || "http://127.0.0.1:8000";
          return [
            {
              source: "/api/:path*",
              destination: `${backendUrl}/api/:path*`,
            },
          ];
        },
      }),
  env: {
    NEXT_PUBLIC_STATIC_MODE: isGithubPages ? "true" : "false",
    NEXT_PUBLIC_BASE_PATH: repoBasePath,
    NEXT_PUBLIC_GITHUB_REPO: "xpick-ed/gemini_stock_analysis",
  },
};

export default nextConfig;
