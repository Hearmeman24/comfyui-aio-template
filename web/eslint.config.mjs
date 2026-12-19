import next from "eslint-config-next";

const config = [...next, { ignores: ["out/**", ".next/**", "src/generated/**"] }];
export default config;
