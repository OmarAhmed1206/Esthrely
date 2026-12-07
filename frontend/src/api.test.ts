import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  ApiError,
  SSEIncompleteError,
  clearToken,
  createSSEParser,
  formatMoney,
  getBudget,
  getMe,
  getToken,
  login,
  setToken,
  streamRequestEvents,
  type ParsedSSEEvent,
} from "./api";

function makeStream(chunks: string[]): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder();
  return new ReadableStream({
    start(controller) {
      for (const chunk of chunks) {
        controller.enqueue(encoder.encode(chunk));
      }
      controller.close();
    },
  });
}

describe("formatMoney", () => {
  it("formats decimal strings with thousands separators without float math", () => {
    expect(formatMoney("2070.00")).toBe("EGP 2,070.00");
    expect(formatMoney("0.30")).toBe("EGP 0.30");
    expect(formatMoney("1234567.89")).toBe("EGP 1,234,567.89");
    expect(formatMoney("-1500.50")).toBe("EGP -1,500.50");
    expect(formatMoney(null)).toBe("—");
  });
});

describe("token storage", () => {
  beforeEach(() => {
    sessionStorage.clear();
    localStorage.clear();
  });

  it("stores the JWT only in sessionStorage and leaves localStorage untouched", () => {
    setToken("jwt-demo-token");
    expect(getToken()).toBe("jwt-demo-token");
    expect(sessionStorage.getItem("shopwise_token")).toBe("jwt-demo-token");
    expect(localStorage.length).toBe(0);

    clearToken();
    expect(getToken()).toBeNull();
    expect(localStorage.length).toBe(0);
  });
});

describe("createSSEParser", () => {
  it("parses chunked events, ignores comments, joins multi-line data, and reads id/event", () => {
    const events: ParsedSSEEvent[] = [];
    const feed = createSSEParser((e) => events.push(e));

    feed(": keep-alive\n\n");
    feed("id: 7\nevent: prog");
    feed('ress\ndata: {"sequence_no":7,\n');
    feed('data: "status":"completed"}\n\n');
    feed('event: done\ndata: {"request_id":"req-1","status":"awaiting_approval"}\n\n');

    expect(events).toHaveLength(2);
    expect(events[0]).toEqual({
      id: 7,
      event: "progress",
      data: '{"sequence_no":7,\n"status":"completed"}',
    });
    expect(events[1]).toEqual({
      id: null,
      event: "done",
      data: '{"request_id":"req-1","status":"awaiting_approval"}',
    });
  });
});

describe("HTTP request & error handling", () => {
  const originalFetch = globalThis.fetch;

  beforeEach(() => {
    sessionStorage.clear();
    localStorage.clear();
  });

  afterEach(() => {
    globalThis.fetch = originalFetch;
    vi.restoreAllMocks();
  });

  it("attaches Bearer token when present", async () => {
    setToken("abc.123.xyz");
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({ id: "u1", email: "u@example.com", display_name: "Omar" }),
        { status: 200, headers: { "Content-Type": "application/json" } }
      )
    );
    globalThis.fetch = fetchMock;

    const me = await getMe();
    expect(me.display_name).toBe("Omar");
    const headers = fetchMock.mock.calls[0][1].headers as Headers;
    expect(headers.get("Authorization")).toBe("Bearer abc.123.xyz");
  });

  it("clears token and dispatches shopwise:unauthorized on 401", async () => {
    setToken("expired-token");
    const unauthorizedListener = vi.fn();
    window.addEventListener("shopwise:unauthorized", unauthorizedListener);

    globalThis.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: "Invalid email or password" }), {
        status: 401,
        headers: { "Content-Type": "application/json" },
      })
    );

    await expect(login("u@example.com", "wrongpass")).rejects.toMatchObject({
      name: "ApiError",
      status: 401,
      message: "Invalid email or password",
    });

    expect(getToken()).toBeNull();
    expect(unauthorizedListener).toHaveBeenCalledTimes(1);
    window.removeEventListener("shopwise:unauthorized", unauthorizedListener);
  });

  it("surfaces 409 detail message and joins 422 validation arrays", async () => {
    globalThis.fetch = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: "Email already registered" }), {
          status: 409,
          headers: { "Content-Type": "application/json" },
        })
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            detail: [
              { msg: "String should have at least 8 characters" },
              { msg: "value is not a valid email address" },
            ],
          }),
          { status: 422, headers: { "Content-Type": "application/json" } }
        )
      );

    await expect(login("a@b.com", "12345678")).rejects.toEqual(
      new ApiError(409, "Email already registered")
    );
    await expect(login("bad", "short")).rejects.toEqual(
      new ApiError(
        422,
        "String should have at least 8 characters; value is not a valid email address"
      )
    );
  });

  it("returns null from getBudget on 404", async () => {
    setToken("valid-token");
    globalThis.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: "No active budget" }), {
        status: 404,
        headers: { "Content-Type": "application/json" },
      })
    );

    await expect(getBudget()).resolves.toBeNull();
  });
});

describe("streamRequestEvents", () => {
  const originalFetch = globalThis.fetch;

  beforeEach(() => {
    sessionStorage.clear();
    setToken("stream-token");
  });

  afterEach(() => {
    globalThis.fetch = originalFetch;
    vi.restoreAllMocks();
  });

  it("sends Last-Event-ID when cursor > 0, emits progress and done", async () => {
    const sseBody = [
      'id: 4\nevent: progress\ndata: {"request_id":"r1","node":"parse_intent","status":"completed","message":"Request understood","replan_attempt":null,"created_at":"2026-12-10T09:00:01Z"}\n\n',
      'event: done\ndata: {"request_id":"r1","status":"awaiting_approval"}\n\n',
    ];

    const fetchMock = vi.fn().mockResolvedValue(
      new Response(makeStream(sseBody), {
        status: 200,
        headers: { "Content-Type": "text/event-stream" },
      })
    );
    globalThis.fetch = fetchMock;

    const onProgress = vi.fn();
    const onDone = vi.fn();
    const onError = vi.fn();
    const controller = new AbortController();

    await streamRequestEvents(
      "r1",
      { onProgress, onDone, onError },
      controller.signal,
      3
    );

    const headers = fetchMock.mock.calls[0][1].headers as Headers;
    expect(headers.get("Last-Event-ID")).toBe("3");
    expect(headers.get("Authorization")).toBe("Bearer stream-token");
    expect(headers.get("Accept")).toBe("text/event-stream");

    expect(onProgress).toHaveBeenCalledTimes(1);
    expect(onProgress.mock.calls[0][0].sequence_no).toBe(4);
    expect(onDone).toHaveBeenCalledWith({
      request_id: "r1",
      status: "awaiting_approval",
    });
    expect(onError).not.toHaveBeenCalled();
  });

  it("throws SSEIncompleteError when stream hits EOF without done", async () => {
    const sseBody = [
      'id: 1\nevent: progress\ndata: {"request_id":"r1","sequence_no":1,"node":"load_context","status":"running","message":"Loading","replan_attempt":null,"created_at":"2026-12-10T09:00:00Z"}\n\n',
    ];

    globalThis.fetch = vi.fn().mockResolvedValue(
      new Response(makeStream(sseBody), {
        status: 200,
        headers: { "Content-Type": "text/event-stream" },
      })
    );

    const onProgress = vi.fn();
    const onDone = vi.fn();
    const onError = vi.fn();
    const controller = new AbortController();

    await expect(
      streamRequestEvents(
        "r1",
        { onProgress, onDone, onError },
        controller.signal
      )
    ).rejects.toBeInstanceOf(SSEIncompleteError);

    expect(onProgress).toHaveBeenCalledTimes(1);
    expect(onDone).not.toHaveBeenCalled();
    expect(onError).toHaveBeenCalledTimes(1);
  });
});
