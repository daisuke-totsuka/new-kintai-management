import { readFile, rename, writeFile } from "node:fs/promises";
import { setTimeout as wait } from "node:timers/promises";
import { resolve } from "node:path";
export class FlaskBridge {
  private sequence = 0;
  private exchange: string;

  constructor() {
    const exchange = process.env.ATTENDANCE_BRIDGE_DIR;
    if (!exchange) throw new Error("BRIDGE_INFRA: Run this suite with scripts/run_attendance_excel.py");
    this.exchange = exchange;
  }

  async call(item: unknown): Promise<any> {
    const number = ++this.sequence;
    const incoming = resolve(this.exchange, "request-" + number + ".json");
    const outgoing = resolve(this.exchange, "response-" + number + ".json");
    await writeFile(incoming + ".tmp", JSON.stringify(item), "utf8");
    await rename(incoming + ".tmp", incoming);
    for (let attempt = 0; attempt < 300; attempt += 1) {
      let payload: string;
      try {
        payload = await readFile(outgoing, "utf8");
      } catch (error: any) {
        if (error.code !== "ENOENT") throw new Error("BRIDGE_INFRA: Unable to read transport reply", { cause: error });
        await wait(10);
        continue;
      }
      const response = JSON.parse(payload);
      if ("error" in response) throw new Error("BRIDGE_INFRA: " + response.error);
      return response.value;
    }
    throw new Error("BRIDGE_INFRA: Timed out waiting for Flask reply " + number);
  }
}

