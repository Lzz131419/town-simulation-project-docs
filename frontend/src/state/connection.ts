/** Realtime connection: hello / frame / letter messages, heartbeat, reconnect with backoff. */

export type ServerMessage =
  | { type: "hello"; seq: number; world: unknown; me: unknown }
  | {
      type: "frame";
      seq: number;
      tick: number;
      clock: { label: string; day: number; minute: number; tick_progress?: number };
      agents: Record<string, unknown>;
      sections: Record<string, unknown>;
      me: unknown | null;
      events: unknown[];
    }
  | { type: "letter"; letter: unknown }
  | { type: "pong"; seq: number }
  | { type: "resync" };

export type Status = "connecting" | "online" | "offline";

export class Connection {
  private ws: WebSocket | null = null;
  private retry = 0;
  private timer: ReturnType<typeof setTimeout> | null = null;
  private beat: ReturnType<typeof setInterval> | null = null;
  private closed = false;
  private lastSeq = 0;

  constructor(
    private onMessage: (m: ServerMessage) => void,
    private onStatus: (s: Status) => void,
  ) {}

  open(): void {
    this.closed = false;
    this.onStatus("connecting");
    const proto = location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${location.host}/api/ws`);
    this.ws = ws;
    ws.onopen = () => {
      this.retry = 0;
      this.onStatus("online");
      this.beat = setInterval(() => this.send({ type: "ping" }), 5000);
    };
    ws.onmessage = (ev) => {
      let msg: ServerMessage;
      try {
        msg = JSON.parse(ev.data);
      } catch {
        return;
      }
      if (msg.type === "frame") {
        if (this.lastSeq && msg.seq < this.lastSeq) return;
        this.lastSeq = msg.seq;
      } else if (msg.type === "hello") {
        this.lastSeq = msg.seq;
      }
      this.onMessage(msg);
    };
    ws.onclose = (ev) => {
      if (this.beat) clearInterval(this.beat);
      this.ws = null;
      if (this.closed || ev.code === 4401) {
        this.onStatus("offline");
        return;
      }
      this.onStatus("connecting");
      const delay = Math.min(15000, 500 * 2 ** this.retry++) + Math.random() * 400;
      this.timer = setTimeout(() => this.open(), delay);
    };
  }

  send(msg: object): void {
    if (this.ws?.readyState === WebSocket.OPEN) this.ws.send(JSON.stringify(msg));
  }

  resync(): void {
    this.send({ type: "resync" });
  }

  close(): void {
    this.closed = true;
    if (this.timer) clearTimeout(this.timer);
    if (this.beat) clearInterval(this.beat);
    this.ws?.close();
  }
}
