// Mock fixtures are for NEXT_PUBLIC_AIO_MOCK=1 builds only: keep them out of the production export.
import { rmSync } from "node:fs";
if (process.env.NEXT_PUBLIC_AIO_MOCK !== "1") rmSync("out/mock", { recursive: true, force: true });
