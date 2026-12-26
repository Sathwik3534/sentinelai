import coreWebVitals from "eslint-config-next/core-web-vitals";
import typescript from "eslint-config-next/typescript";

const noStyle = { propName: "style", message: "Our CSP blocks inline styles in the live app. Use a class." };

const config = [
  ...coreWebVitals,
  ...typescript,
  { ignores: [".next/", "next-env.d.ts"] },
  { files: ["**/*.tsx"], rules: { "react/forbid-dom-props": ["error", { forbid: [noStyle] }] } },
];

export default config;
