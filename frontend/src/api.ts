import type {
  ActiveMemory,
  ApproveResult,
  AuthResponse,
  Budget,
  BudgetInput,
  Cart,
  CartCheckoutResult,
  ConstraintType,
  Conversation,
  MemoryProposal,
  MemoryValue,
  Message,
  Order,
  Profile,
  ProgressEventMessage,
  RequestStatus,
  ShoppingRequestAccepted,
  ShoppingRequestListItem,
  ShoppingResult,
  User,
} from "./types";

const TOKEN_KEY = "shopwise_token";

const TERMINAL_STATUSES: ReadonlySet<RequestStatus> = new Set([
  "awaiting_approval",
  "infeasible",
  "completed",
  "failed",
  "approved",
  "rejected",
]);

function getBaseUrl(): string {
  const raw = (import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1").trim().replace(/\/+$/, "");
  return raw.endsWith("/api/v1") ? raw : `${raw}/api/v1`;
}

export function getToken(): string | null {
  return sessionStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  sessionStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  sessionStorage.removeItem(TOKEN_KEY);
}

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export class SSEIncompleteError extends Error {
  constructor(message = "Stream ended before completion") {
    super(message);
    this.name = "SSEIncompleteError";
  }
}

export interface ParsedSSEEvent {
  id: number | null;
  event: string;
  data: string;
}

function handleUnauthorized(): void {
  clearToken();
  window.dispatchEvent(new Event("shopwise:unauthorized"));
}

async function extractErrorMessage(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as {
      detail?: string | Array<{ msg?: string }>;
    };
    if (typeof body.detail === "string" && body.detail.trim()) {
      return body.detail;
    }
    if (Array.isArray(body.detail)) {
      const joined = body.detail
        .map((item) => item?.msg)
        .filter((msg): msg is string => Boolean(msg && msg.trim()))
        .join("; ");
      if (joined) return joined;
    }
  } catch {
    // Non-JSON error body
  }
  return response.statusText || `Request failed (${response.status})`;
}

async function request<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const headers = new Headers(options.headers);
  if (options.body !== undefined && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const token = getToken();
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const response = await fetch(`${getBaseUrl()}${path}`, {
    ...options,
    headers,
  });

  if (response.status === 401) {
    handleUnauthorized();
    const message = await extractErrorMessage(response);
    throw new ApiError(401, message);
  }

  if (!response.ok) {
    const message = await extractErrorMessage(response);
    throw new ApiError(response.status, message);
  }

  return (await response.json()) as T;
}

export async function register(
  display_name: string,
  email: string,
  password: string
): Promise<AuthResponse> {
  return request<AuthResponse>("/auth/register", {
    method: "POST",
    body: JSON.stringify({ display_name, email, password }),
  });
}

export async function login(
  email: string,
  password: string
): Promise<AuthResponse> {
  return request<AuthResponse>("/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
}

export async function getMe(): Promise<User> {
  return request<User>("/me");
}

export async function getProfile(): Promise<Profile> {
  return request<Profile>("/profile");
}

export async function putProfile(
  payload: Profile["preferred_language"] | Partial<Profile>
): Promise<Profile> {
  const body =
    typeof payload === "string" ? { preferred_language: payload } : payload;
  return request<Profile>("/profile", {
    method: "PUT",
    body: JSON.stringify(body),
  });
}

export async function submitAddressPin(
  address_pin: string,
  confirm_pin?: string
): Promise<{ unlocked: boolean; has_address_pin: boolean }> {
  return request<{ unlocked: boolean; has_address_pin: boolean }>(
    "/profile/address-pin",
    {
      method: "POST",
      body: JSON.stringify(
        confirm_pin !== undefined
          ? { address_pin, confirm_pin }
          : { address_pin }
      ),
    }
  );
}

export async function getBudget(): Promise<Budget | null> {
  try {
    return await request<Budget>("/budget");
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) {
      return null;
    }
    throw err;
  }
}

export async function putBudget(input: BudgetInput): Promise<Budget> {
  return request<Budget>("/budget", {
    method: "PUT",
    body: JSON.stringify(input),
  });
}

export async function listConversations(): Promise<Conversation[]> {
  const res = await request<{ items: Conversation[] }>("/conversations");
  return res.items;
}

export async function createConversation(
  payload: { title?: string } = {}
): Promise<Conversation> {
  return request<Conversation>("/conversations", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function listMessages(conversationId: string): Promise<Message[]> {
  const res = await request<{ items: Message[] }>(
    `/conversations/${conversationId}/messages`
  );
  return res.items;
}

export async function createShoppingRequest(payload: {
  conversation_id: string | null;
  message: string;
}): Promise<ShoppingRequestAccepted> {
  return request<ShoppingRequestAccepted>("/shopping-requests", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function getShoppingRequest(
  requestId: string
): Promise<ShoppingResult> {
  return request<ShoppingResult>(`/shopping-requests/${requestId}`);
}

export async function listShoppingRequests(): Promise<
  ShoppingRequestListItem[]
> {
  const res = await request<{ items: ShoppingRequestListItem[] }>(
    "/shopping-requests"
  );
  return res.items;
}

export function createSSEParser(
  onEvent: (event: ParsedSSEEvent) => void
): (chunk: string) => void {
  let buffer = "";
  let currentId: number | null = null;
  let currentEvent = "message";
  let dataLines: string[] = [];

  const dispatchIfReady = () => {
    if (dataLines.length === 0 && currentEvent === "message" && currentId === null) {
      return;
    }
    if (dataLines.length > 0) {
      onEvent({
        id: currentId,
        event: currentEvent,
        data: dataLines.join("\n"),
      });
    }
    currentId = null;
    currentEvent = "message";
    dataLines = [];
  };

  const processLine = (rawLine: string) => {
    const line = rawLine.endsWith("\r") ? rawLine.slice(0, -1) : rawLine;
    if (line === "") {
      dispatchIfReady();
      return;
    }
    if (line.startsWith(":")) {
      return;
    }
    const colonIndex = line.indexOf(":");
    const field = colonIndex === -1 ? line : line.slice(0, colonIndex);
    let value = colonIndex === -1 ? "" : line.slice(colonIndex + 1);
    if (value.startsWith(" ")) {
      value = value.slice(1);
    }

    if (field === "id") {
      if (/^\d+$/.test(value)) {
        currentId = Number.parseInt(value, 10);
      }
    } else if (field === "event") {
      currentEvent = value || "message";
    } else if (field === "data") {
      dataLines.push(value);
    }
  };

  return (chunk: string) => {
    buffer += chunk;
    let newlineIndex = buffer.indexOf("\n");
    while (newlineIndex !== -1) {
      const line = buffer.slice(0, newlineIndex);
      buffer = buffer.slice(newlineIndex + 1);
      processLine(line);
      newlineIndex = buffer.indexOf("\n");
    }
  };
}

export async function streamRequestEvents(
  requestId: string,
  handlers: {
    onProgress: (event: ProgressEventMessage) => void;
    onDone: (payload: { request_id: string; status: RequestStatus }) => void;
    onError: (error: Error) => void;
  },
  signal: AbortSignal,
  lastEventId = 0
): Promise<void> {
  const headers = new Headers({
    Accept: "text/event-stream",
  });
  const token = getToken();
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (lastEventId > 0) {
    headers.set("Last-Event-ID", String(lastEventId));
  }

  let response: Response;
  try {
    response = await fetch(
      `${getBaseUrl()}/shopping-requests/${requestId}/events`,
      {
        method: "GET",
        headers,
        signal,
      }
    );
  } catch (err) {
    if (signal.aborted) return;
    const error = err instanceof Error ? err : new Error("Network error");
    handlers.onError(error);
    throw error;
  }

  if (response.status === 401) {
    handleUnauthorized();
    const message = await extractErrorMessage(response);
    const err = new ApiError(401, message);
    handlers.onError(err);
    throw err;
  }

  if (!response.ok) {
    const message = await extractErrorMessage(response);
    const err = new ApiError(response.status, message);
    handlers.onError(err);
    throw err;
  }

  if (!response.body) {
    const err = new SSEIncompleteError("Empty response body");
    handlers.onError(err);
    throw err;
  }

  let receivedDone = false;
  const parser = createSSEParser((sseEvent) => {
    if (sseEvent.event === "progress") {
      try {
        const parsed = JSON.parse(sseEvent.data) as ProgressEventMessage;
        if (
          sseEvent.id !== null &&
          typeof parsed.sequence_no !== "number"
        ) {
          parsed.sequence_no = sseEvent.id;
        }
        handlers.onProgress(parsed);
      } catch {
        // Ignore malformed progress JSON
      }
    } else if (sseEvent.event === "done") {
      receivedDone = true;
      try {
        const parsed = JSON.parse(sseEvent.data) as {
          request_id: string;
          status: RequestStatus;
        };
        handlers.onDone(parsed);
      } catch {
        handlers.onDone({ request_id: requestId, status: "completed" });
      }
    }
  });

  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8");

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) {
        const tail = decoder.decode();
        if (tail) parser(tail);
        parser("\n\n");
        break;
      }
      if (value) {
        parser(decoder.decode(value, { stream: true }));
      }
      if (receivedDone) {
        await reader.cancel().catch(() => {});
        break;
      }
    }
  } catch (err) {
    if (signal.aborted) return;
    const error = err instanceof Error ? err : new Error("Stream read failed");
    handlers.onError(error);
    throw error;
  }

  if (!receivedDone && !signal.aborted) {
    const err = new SSEIncompleteError();
    handlers.onError(err);
    throw err;
  }
}

export async function pollRequestUntilDone(
  requestId: string,
  onUpdate: (result: ShoppingResult) => void,
  signal: AbortSignal
): Promise<ShoppingResult | null> {
  while (!signal.aborted) {
    const result = await getShoppingRequest(requestId);
    if (signal.aborted) return null;
    onUpdate(result);
    if (TERMINAL_STATUSES.has(result.status)) {
      return result;
    }
    await new Promise<void>((resolve) => {
      const timer = setTimeout(resolve, 1000);
      signal.addEventListener(
        "abort",
        () => {
          clearTimeout(timer);
          resolve();
        },
        { once: true }
      );
    });
  }
  return null;
}

export async function listMemories(): Promise<ActiveMemory[]> {
  const res = await request<{ items: ActiveMemory[] }>("/memories");
  return res.items;
}

export async function listProposals(): Promise<MemoryProposal[]> {
  const res = await request<{ items: MemoryProposal[] }>("/memories/proposals");
  return res.items;
}

export async function acceptProposal(
  proposalId: string
): Promise<{ proposal_id: string; memory_id: string; status: string }> {
  return request(`/memories/proposals/${proposalId}/accept`, {
    method: "POST",
  });
}

export async function rejectProposal(
  proposalId: string
): Promise<{ proposal_id: string; status: string }> {
  return request(`/memories/proposals/${proposalId}/reject`, {
    method: "POST",
  });
}

export async function updateMemory(
  memoryId: string,
  payload: { value: MemoryValue; constraint_type: ConstraintType }
): Promise<ActiveMemory> {
  return request<ActiveMemory>(`/memories/${memoryId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function deleteMemory(
  memoryId: string
): Promise<{ memory_id: string; status: string }> {
  return request(`/memories/${memoryId}`, {
    method: "DELETE",
  });
}

export async function selectOffer(
  requestId: string,
  offerIdOrIds: string | string[]
): Promise<ShoppingResult> {
  const payload = Array.isArray(offerIdOrIds)
    ? { offer_ids: offerIdOrIds }
    : { offer_id: offerIdOrIds };
  return request<ShoppingResult>(
    `/shopping-requests/${requestId}/select-offer`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

export async function approveRequest(
  requestId: string
): Promise<ApproveResult> {
  return request<ApproveResult>(`/shopping-requests/${requestId}/approve`, {
    method: "POST",
  });
}

export async function rejectRequest(
  requestId: string
): Promise<{ request_id: string; status: string }> {
  return request(`/shopping-requests/${requestId}/reject`, {
    method: "POST",
  });
}

export async function listOrders(): Promise<Order[]> {
  const res = await request<{ items: Order[] }>("/orders");
  return res.items;
}

export async function getCart(): Promise<Cart> {
  return request<Cart>("/cart");
}

export async function removeCartItem(itemId: string): Promise<Cart> {
  return request<Cart>(`/cart/items/${itemId}`, {
    method: "DELETE",
  });
}

export async function checkoutCart(): Promise<CartCheckoutResult> {
  return request<CartCheckoutResult>("/cart/checkout", {
    method: "POST",
  });
}

export async function checkoutCartItem(
  itemId: string
): Promise<CartCheckoutResult> {
  return request<CartCheckoutResult>(`/cart/items/${itemId}/checkout`, {
    method: "POST",
  });
}

import { toArabicDigits, type PreferredLanguage } from "./i18n";

export function formatMoney(
  value: string | null | undefined,
  language: PreferredLanguage = "en"
): string {
  if (!value) return "—";
  const trimmed = value.trim();
  if (!trimmed) return "—";
  const negative = trimmed.startsWith("-");
  const unsigned = negative ? trimmed.slice(1) : trimmed;
  const dotIndex = unsigned.indexOf(".");
  const intPart = dotIndex === -1 ? unsigned : unsigned.slice(0, dotIndex);
  const decPart = dotIndex === -1 ? "" : unsigned.slice(dotIndex);
  const grouped = intPart.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  if (language === "ar") {
    const arInt = toArabicDigits(grouped).replace(/,/g, "٬");
    const arDec = decPart ? toArabicDigits(decPart).replace(".", "٫") : "";
    return `${negative ? "-" : ""}${arInt}${arDec} ج.م.`;
  }
  return `EGP ${negative ? "-" : ""}${grouped}${decPart}`;
}

export function isExternalHttpUrl(url: string | null | undefined): url is string {
  return Boolean(url && /^https?:\/\//i.test(url.trim()));
}

export function extractHostname(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return "store";
  }
}

export function formatVariantParts(
  variant: Record<string, string> | null | undefined
): string[] {
  if (!variant) return [];
  const parts: string[] = [];
  if (variant.size) {
    parts.push(
      `Size: ${`${variant.size_system ?? ""} ${variant.size}`.trim()}`
    );
  }
  if (variant.color) {
    parts.push(`Colour: ${variant.color}`);
  }
  for (const [rawKey, rawValue] of Object.entries(variant)) {
    if (
      rawKey === "size" ||
      rawKey === "size_system" ||
      rawKey === "color" ||
      !rawValue
    ) {
      continue;
    }
    const label = rawKey.replace(/_/g, " ");
    const title = label.charAt(0).toUpperCase() + label.slice(1);
    parts.push(`${title}: ${rawValue}`);
  }
  return parts;
}
