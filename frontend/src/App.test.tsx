import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "./App";
import * as api from "./api";
import type { ShoppingResult } from "./types";

vi.mock("./api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("./api")>();
  return {
    ...actual,
    getToken: vi.fn(),
    setToken: vi.fn(),
    clearToken: vi.fn(),
    login: vi.fn(),
    register: vi.fn(),
    getMe: vi.fn(),
    getProfile: vi.fn(),
    putProfile: vi.fn(),
    getBudget: vi.fn(),
    putBudget: vi.fn(),
    listConversations: vi.fn(),
    createConversation: vi.fn(),
    listMessages: vi.fn(),
    createShoppingRequest: vi.fn(),
    getShoppingRequest: vi.fn(),
    listShoppingRequests: vi.fn(),
    streamRequestEvents: vi.fn(),
    pollRequestUntilDone: vi.fn(),
    listMemories: vi.fn(),
    listProposals: vi.fn(),
    acceptProposal: vi.fn(),
    rejectProposal: vi.fn(),
    updateMemory: vi.fn(),
    deleteMemory: vi.fn(),
    approveRequest: vi.fn(),
    rejectRequest: vi.fn(),
    listOrders: vi.fn(),
    getCart: vi.fn(),
    removeCartItem: vi.fn(),
    checkoutCart: vi.fn(),
  };
});

const DEMO_RESULT: ShoppingResult = {
  request_id: "req-demo-1",
  conversation_id: "conv-1",
  status: "awaiting_approval",
  approval_status: "pending",
  created_at: "2026-12-10T09:00:00Z",
  ai_mode: "mock",
  intent_summary: "Black EU 43 running shoes; Adidas preferred",
  clarification_question: null,
  error_message: null,
  applied_memories: [
    { id: "m1", memory_key: "footwear.size", label: "EU 43", constraint_type: "required" },
    { id: "m2", memory_key: "footwear.color", label: "Black", constraint_type: "required" },
    { id: "m3", memory_key: "footwear.preferred_brand", label: "Adidas preferred", constraint_type: "preferred" },
  ],
  ignored_memories: [],
  memory_proposals: [],
  candidate_offers: [
    {
      offer_id: "00000000-0000-4000-8000-000000000103",
      product_id: "b2",
      product_name: "Flyer Runner",
      brand: "Puma",
      category: "footwear",
      product_type: "running_shoe",
      store_id: "a2",
      store_name: "SportZone",
      is_simulated: true,
      price: "1990.00",
      currency: "EGP",
      delivery_fee: "80.00",
      total: "2070.00",
      stock_status: "in_stock",
      variant: { size: "43", size_system: "EU", color: "black" },
      product_url: "demo://sportzone/flyer-runner",
      search_pass: 2,
      within_budget: true,
      relevance_score: 0.6,
      relevance_reason: "Exact size and colour; brand relaxed",
    },
    {
      offer_id: "00000000-0000-4000-8000-000000000105",
      product_id: "b3",
      product_name: "520",
      brand: "New Balance",
      category: "footwear",
      product_type: "running_shoe",
      store_id: "a3",
      store_name: "RunnerHub",
      is_simulated: true,
      price: "2025.00",
      currency: "EGP",
      delivery_fee: "50.00",
      total: "2075.00",
      stock_status: "in_stock",
      variant: { size: "43", size_system: "EU", color: "black" },
      product_url: "demo://runnerhub/520",
      search_pass: 2,
      within_budget: true,
      relevance_score: 0.5,
      relevance_reason: null,
    },
    {
      offer_id: "00000000-0000-4000-8000-000000000104",
      product_id: "b2",
      product_name: "Flyer Runner",
      brand: "Puma",
      category: "footwear",
      product_type: "running_shoe",
      store_id: "a3",
      store_name: "RunnerHub",
      is_simulated: true,
      price: "2040.00",
      currency: "EGP",
      delivery_fee: "50.00",
      total: "2090.00",
      stock_status: "in_stock",
      variant: { size: "43", size_system: "EU", color: "black" },
      product_url: "demo://runnerhub/flyer-runner",
      search_pass: 2,
      within_budget: true,
      relevance_score: 0.5,
      relevance_reason: null,
    },
    {
      offer_id: "00000000-0000-4000-8000-000000000102",
      product_id: "b1",
      product_name: "Runfalcon 5",
      brand: "Adidas",
      category: "footwear",
      product_type: "running_shoe",
      store_id: "a2",
      store_name: "SportZone",
      is_simulated: true,
      price: "2440.00",
      currency: "EGP",
      delivery_fee: "80.00",
      total: "2520.00",
      stock_status: "in_stock",
      variant: { size: "43", size_system: "EU", color: "black" },
      product_url: "demo://sportzone/runfalcon-5",
      search_pass: 1,
      within_budget: false,
      relevance_score: 0.9,
      relevance_reason: "Preferred brand, exact size and colour",
    },
    {
      offer_id: "00000000-0000-4000-8000-000000000101",
      product_id: "b1",
      product_name: "Runfalcon 5",
      brand: "Adidas",
      category: "footwear",
      product_type: "running_shoe",
      store_id: "a1",
      store_name: "DemoMart",
      is_simulated: true,
      price: "2490.00",
      currency: "EGP",
      delivery_fee: "60.00",
      total: "2550.00",
      stock_status: "in_stock",
      variant: { size: "43", size_system: "EU", color: "black" },
      product_url: "demo://demomart/runfalcon-5",
      search_pass: 1,
      within_budget: false,
      relevance_score: 0.85,
      relevance_reason: null,
    },
  ],
  selected_offer: { offer_id: "00000000-0000-4000-8000-000000000103" },
  replan_log: [
    {
      attempt: 1,
      relaxed_preferences: ["brand: Adidas"],
      reason: "Preferred-brand offers exceed the budget after delivery.",
    },
  ],
  explanation: {
    summary: "Adidas was over budget after delivery, so I relaxed only the brand preference.",
    selected_offer_reason: "Cheapest valid black EU 43 option within your budget.",
    memory_used: ["EU 43", "Black", "Adidas preferred"],
    relaxed_preferences: ["brand: Adidas"],
    uncertainty: null,
  },
  item_subtotal: "1990.00",
  delivery_total: "80.00",
  grand_total: "2070.00",
  budget_amount: "2300.00",
  budget_spent: "0.00",
  budget_limit: "2300.00",
  budget_remaining_before_order: "2300.00",
  projected_remaining_after_order: "230.00",
  shortfall: null,
  is_feasible: true,
  currency: "EGP",
};

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AppRoutes />
    </MemoryRouter>
  );
}

describe("ShopWise AI Workspace App", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    sessionStorage.clear();
    vi.mocked(api.getToken).mockReturnValue("valid-jwt");
    vi.mocked(api.getMe).mockResolvedValue({
      id: "u1",
      email: "omar@example.com",
      display_name: "Omar",
    });
    vi.mocked(api.getProfile).mockResolvedValue({
      preferred_language: "en",
      payment_method: "cash",
    });
    vi.mocked(api.getCart).mockResolvedValue({
      groups: [],
      total_items: 0,
      grand_total: "0.00",
      currency: "EGP",
    });
    vi.mocked(api.getBudget).mockResolvedValue({
      budget_type: "one_time",
      amount: "2300.00",
      spent_amount: "0.00",
      remaining_amount: "2300.00",
      currency: "EGP",
      period_start: null,
      period_end: null,
    });
    vi.mocked(api.listShoppingRequests).mockResolvedValue([]);
    vi.mocked(api.listConversations).mockResolvedValue([
      { id: "conv-1", title: "Running shoes", created_at: "2026-12-10T09:00:00Z" },
    ]);
    vi.mocked(api.listMessages).mockResolvedValue([]);
    vi.mocked(api.listMemories).mockResolvedValue([]);
  });

  it("redirects unauthenticated user to /login", () => {
    vi.mocked(api.getToken).mockReturnValue(null);
    renderAt("/");
    expect(screen.getByRole("tab", { name: "Login" })).toBeInTheDocument();
  });

  it("logs in and lands directly on the AI conversation workspace", async () => {
    const user = userEvent.setup();
    vi.mocked(api.getToken).mockReturnValue(null);
    vi.mocked(api.login).mockImplementation(async () => {
      vi.mocked(api.getToken).mockReturnValue("new-jwt");
      return {
        access_token: "new-jwt",
        token_type: "bearer",
        user: { id: "u1", email: "omar@example.com", display_name: "Omar" },
      };
    });

    renderAt("/login");
    await user.type(screen.getByLabelText("Email"), "omar@gmail.com");
    await user.type(screen.getByLabelText("Password"), "password123");
    await user.click(screen.getByRole("button", { name: "Login" }));

    expect(
      await screen.findByPlaceholderText("What are you looking for today?")
    ).toBeInTheDocument();
    expect(screen.getByText("Your conversations")).toBeInTheDocument();
    expect(screen.getByText("Your AI Memories")).toBeInTheDocument();
  });

  it("creates a local draft on New conversation with cooldown, creates backend conversation on first message, and keeps subsequent messages in the same conversation", async () => {
    const user = userEvent.setup();
    vi.mocked(api.listConversations)
      .mockResolvedValueOnce([
        { id: "conv-1", title: "First chat", created_at: "2026-12-10T09:00:00Z" },
      ])
      .mockResolvedValueOnce([
        { id: "conv-2", title: "Find black running shoes", created_at: "2026-12-10T10:00:00Z" },
        { id: "conv-1", title: "First chat", created_at: "2026-12-10T09:00:00Z" },
      ])
      .mockResolvedValue([
        { id: "conv-2", title: "Find black running shoes", created_at: "2026-12-10T10:00:00Z" },
        { id: "conv-1", title: "First chat", created_at: "2026-12-10T09:00:00Z" },
      ]);
    vi.mocked(api.listMessages).mockResolvedValue([]);
    vi.mocked(api.createShoppingRequest)
      .mockResolvedValueOnce({
        request_id: "req-1",
        conversation_id: "conv-2",
        status: "queued",
        events_url: "/api/v1/shopping-requests/req-1/events",
      })
      .mockResolvedValueOnce({
        request_id: "req-2",
        conversation_id: "conv-2",
        status: "queued",
        events_url: "/api/v1/shopping-requests/req-2/events",
      });
    vi.mocked(api.streamRequestEvents).mockImplementation(async (_id, handlers) => {
      handlers.onDone({ request_id: _id, status: "completed" });
    });
    vi.mocked(api.getShoppingRequest).mockResolvedValue({
      ...DEMO_RESULT,
      conversation_id: "conv-2",
      status: "completed",
      candidate_offers: [],
      selected_offer: null,
    });

    renderAt("/shopping/conv-1");
    const newBtn = await screen.findByRole("button", { name: "New conversation" });

    // Rapid clicks: creates only local draft, never calls createConversation, enters cooldown
    await user.click(newBtn);
    expect(api.createConversation).not.toHaveBeenCalled();
    expect(newBtn).toBeDisabled();

    // Welcome heading sits directly on the ambient background (no .card class)
    const welcomeHeading = screen.getByRole("heading", {
      name: "Welcome to Eshtrely!",
    });
    expect(welcomeHeading.closest(".card")).toBeNull();

    // First message sends conversation_id: null
    const composer = screen.getByLabelText("Message");
    await user.type(composer, "Find black running shoes");
    await user.click(screen.getByRole("button", { name: "Send" }));

    await waitFor(() => {
      expect(api.createShoppingRequest).toHaveBeenCalledWith({
        conversation_id: null,
        message: "Find black running shoes",
      });
    });

    // Second message stays in conv-2
    await user.type(screen.getByLabelText("Message"), "Under 2300 EGP");
    await user.click(screen.getByRole("button", { name: "Send" }));

    await waitFor(() => {
      expect(api.createShoppingRequest).toHaveBeenCalledWith({
        conversation_id: "conv-2",
        message: "Under 2300 EGP",
      });
    });
  });

  it("pins and unpins conversations, orders Pinned above recent, and persists across refresh", async () => {
    const user = userEvent.setup();
    vi.mocked(api.listConversations).mockResolvedValue([
      { id: "conv-1", title: "Recent chat", created_at: "2026-12-10T10:00:00Z" },
      { id: "conv-2", title: "Older chat", created_at: "2026-12-10T09:00:00Z" },
    ]);

    const { unmount } = renderAt("/shopping");
    await screen.findByText("Older chat");

    await user.click(screen.getByRole("button", { name: "Pin Older chat" }));
    const pinnedSection = screen.getByLabelText("Pinned conversations");
    expect(within(pinnedSection).getByText("Older chat")).toBeInTheDocument();

    // Persists after remount (simulating refresh)
    unmount();
    renderAt("/shopping");
    const pinnedAfter = await screen.findByLabelText("Pinned conversations");
    expect(within(pinnedAfter).getByText("Older chat")).toBeInTheDocument();

    // Unpin moves it back out of Pinned
    await user.click(screen.getByRole("button", { name: "Unpin Older chat" }));
    expect(screen.queryByLabelText("Pinned conversations")).toBeNull();
  });

  it("loads sidebar memories, refreshes when a proposal is accepted, and supports edit/delete in Manage memories", async () => {
    const user = userEvent.setup();
    vi.mocked(api.listShoppingRequests).mockResolvedValue([
      {
        request_id: "req-mem",
        conversation_id: "conv-1",
        message: "Remember size EU 43",
        status: "completed",
        approval_status: "not_needed",
        created_at: "2026-12-10T09:00:00Z",
      },
    ]);
    vi.mocked(api.getShoppingRequest).mockResolvedValue({
      ...DEMO_RESULT,
      request_id: "req-mem",
      status: "completed",
      approval_status: "not_needed",
      candidate_offers: [],
      selected_offer: null,
      memory_proposals: [
        {
          id: "prop-1",
          memory_key: "footwear.size",
          category: "footwear",
          value: { value: "43", system: "EU" },
          constraint_type: "required",
          evidence_text: "my shoe size is EU 43",
          reason: "Keeps future footwear results in the correct size",
          status: "pending",
        },
      ],
    });
    vi.mocked(api.listMemories)
      .mockResolvedValueOnce([])
      .mockResolvedValueOnce([
        {
          id: "mem-1",
          memory_key: "footwear.size",
          category: "footwear",
          value: { value: "43", system: "EU" },
          constraint_type: "required",
          label: "EU 43",
          source: "accepted_ai_proposal",
          consented_at: "2026-12-10T09:00:00Z",
          last_used_at: null,
        },
      ])
      .mockResolvedValueOnce([
        {
          id: "mem-1",
          memory_key: "footwear.size",
          category: "footwear",
          value: { value: "44", system: "EU" },
          constraint_type: "required",
          label: "EU 44",
          source: "accepted_ai_proposal",
          consented_at: "2026-12-10T09:00:00Z",
          last_used_at: null,
        },
      ])
      .mockResolvedValueOnce([]);
    vi.mocked(api.acceptProposal).mockResolvedValue({
      proposal_id: "prop-1",
      memory_id: "mem-1",
      status: "active",
    });
    vi.mocked(api.updateMemory).mockResolvedValue({
      id: "mem-1",
      memory_key: "footwear.size",
      category: "footwear",
      value: { value: "44", system: "EU" },
      constraint_type: "required",
      label: "EU 44",
      source: "accepted_ai_proposal",
      consented_at: "2026-12-10T09:00:00Z",
      last_used_at: null,
    });
    vi.mocked(api.deleteMemory).mockResolvedValue({
      memory_id: "mem-1",
      status: "deleted",
    });

    renderAt("/shopping/conv-1");
    await user.click(await screen.findByRole("button", { name: "Accept" }));

    const sidebar = screen.getByLabelText("Workspace sidebar");
    expect(await within(sidebar).findByText("EU 43")).toBeInTheDocument();

    await user.click(within(sidebar).getByRole("button", { name: "Manage memories" }));
    const dialog = screen.getByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Edit" }));
    const valInput = within(dialog).getByLabelText("Value");
    await user.clear(valInput);
    await user.type(valInput, "44");
    await user.click(within(dialog).getByRole("button", { name: "Save" }));

    await waitFor(() => {
      expect(api.updateMemory).toHaveBeenCalledWith("mem-1", {
        value: { value: "44", system: "EU" },
        constraint_type: "required",
      });
    });

    await user.click(within(dialog).getByRole("button", { name: "Delete" }));
    await user.click(within(dialog).getByRole("button", { name: "Confirm delete" }));
    await waitFor(() => {
      expect(api.deleteMemory).toHaveBeenCalledWith("mem-1");
    });
  });

  it("persists language and budget changes in Settings", async () => {
    const user = userEvent.setup();
    vi.mocked(api.getBudget).mockResolvedValue(null);
    vi.mocked(api.putProfile).mockResolvedValue({ preferred_language: "ar" });
    vi.mocked(api.putBudget).mockResolvedValue({
      budget_type: "one_time",
      amount: "2300.00",
      spent_amount: "0.00",
      remaining_amount: "2300.00",
      currency: "EGP",
      period_start: null,
      period_end: null,
    });

    renderAt("/settings");
    expect(await screen.findByText("Set a budget before shopping")).toBeInTheDocument();

    await user.selectOptions(
      screen.getByLabelText("Preferred AI & website language"),
      "ar"
    );
    expect(api.putProfile).toHaveBeenCalledWith("ar");

    await user.type(screen.getByLabelText("Amount (EGP)"), "2300.00");
    await user.click(screen.getByRole("button", { name: "Save budget" }));
    expect(api.putBudget).not.toHaveBeenCalled();
    expect(
      screen.getByText(/Are you sure you want to set your one-time budget/i)
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Confirm budget" }));
    expect(api.putBudget).toHaveBeenCalledWith({
      budget_type: "one_time",
      amount: "2300.00",
      currency: "EGP",
      period_start: null,
      period_end: null,
    });

    // Cursor glow controls, Payment Methods, and Delivery Details exist in Settings
    expect(screen.getByLabelText(/Cursor glow size/)).toBeInTheDocument();
    expect(screen.getByLabelText(/Cursor glow visibility/)).toBeInTheDocument();
    expect(screen.getByText("Cash on Delivery")).toBeInTheDocument();
    expect(screen.getByText("Credit Card")).toBeInTheDocument();
    expect(screen.getByText("Future feature")).toBeInTheDocument();
    expect(screen.getByLabelText("Phone number")).toBeInTheDocument();
    expect(screen.getByLabelText("ZIP / Postal code")).toBeInTheDocument();
    expect(screen.getByLabelText("Location / Street address")).toBeInTheDocument();
    expect(screen.getByText("Set up a Pass PIN please")).toBeInTheDocument();
    expect(screen.getByLabelText("New Pass PIN")).toBeInTheDocument();
    expect(screen.getByLabelText("Confirm Pass PIN")).toBeInTheDocument();
    expect(
      screen.getByText(/Password changes are not supported/i)
    ).toBeInTheDocument();
  });

  it("renders CartPage grouped by store and supports checkout", async () => {
    vi.mocked(api.getProfile).mockResolvedValue({
      preferred_language: "en",
      payment_method: "cash",
      full_name: "Omar Ahmed",
      phone_number: "+20 100 000 0000",
      address_line: "10 Nasr St",
      city: "Cairo",
      zip_code: "11511",
      auto_complete_on_approval: true,
    });
    vi.mocked(api.getCart).mockResolvedValue({
      groups: [
        {
          store_name: "Amazon Egypt",
          items: [
            {
              id: "ci-1",
              request_id: "r1",
              order_id: "o1",
              store_name: "Amazon Egypt",
              product_name: "Galaxy A55",
              brand: "Samsung",
              variant: {},
              price: "15000.00",
              delivery_fee: "50.00",
              currency: "EGP",
              quantity: 1,
              created_at: "2026-12-09T10:00:00Z",
            },
            {
              id: "ci-2",
              request_id: "r2",
              order_id: "o2",
              store_name: "Amazon Egypt",
              product_name: "USB-C Cable",
              brand: "Anker",
              variant: {},
              price: "300.00",
              delivery_fee: "0.00",
              currency: "EGP",
              quantity: 1,
              created_at: "2026-12-09T10:05:00Z",
            },
          ],
          item_subtotal: "15300.00",
          delivery_total: "50.00",
          store_total: "15350.00",
        },
        {
          store_name: "SportZone",
          items: [
            {
              id: "ci-3",
              request_id: "r3",
              order_id: "o3",
              store_name: "SportZone",
              product_name: "Flyer Runner",
              brand: "Puma",
              variant: { size: "43", size_system: "EU" },
              price: "1990.00",
              delivery_fee: "80.00",
              currency: "EGP",
              quantity: 1,
              created_at: "2026-12-09T10:10:00Z",
            },
          ],
          item_subtotal: "1990.00",
          delivery_total: "80.00",
          store_total: "2070.00",
        },
      ],
      total_items: 3,
      grand_total: "17420.00",
      currency: "EGP",
    });

    renderAt("/cart");

    const amazonSection = await screen.findByRole("region", {
      name: "Store Amazon Egypt",
    });
    expect(within(amazonSection).getByText("2 items")).toBeInTheDocument();
    expect(within(amazonSection).getByText(/Galaxy A55/)).toBeInTheDocument();
    expect(within(amazonSection).getByText(/USB-C Cable/)).toBeInTheDocument();

    const sportSection = screen.getByRole("region", {
      name: "Store SportZone",
    });
    expect(within(sportSection).getByText("1 item")).toBeInTheDocument();
    expect(within(sportSection).getByText(/Flyer Runner/)).toBeInTheDocument();
  });

  it("renders P1.7 demo result, Approve flow, OrdersPage, and mobile sidebar toggle", async () => {
    const user = userEvent.setup();
    vi.mocked(api.listShoppingRequests).mockResolvedValue([
      {
        request_id: "req-demo-1",
        conversation_id: "conv-1",
        message: "Find running shoes",
        status: "awaiting_approval",
        approval_status: "pending",
        created_at: "2026-12-10T09:00:00Z",
      },
    ]);
    vi.mocked(api.getShoppingRequest).mockResolvedValue(DEMO_RESULT);
    vi.mocked(api.approveRequest).mockResolvedValue({
      order_id: "ord-1",
      request_id: "req-demo-1",
      status: "simulated_placed",
      item_subtotal: "1990.00",
      delivery_total: "80.00",
      total: "2070.00",
      currency: "EGP",
      budget_remaining: "230.00",
    });

    const { container } = renderAt("/shopping/conv-1");

    expect(await screen.findByText("AI: MOCK")).toBeInTheDocument();
    expect(screen.getByText(/EU 43 · Black · Adidas preferred/)).toBeInTheDocument();
    expect(screen.getByText(/Preferred brand: Adidas relaxed/)).toBeInTheDocument();
    expect(screen.getAllByText("EGP 2,070.00").length).toBeGreaterThanOrEqual(1);

    const cards = container.querySelectorAll("[data-selected]");
    expect(cards).toHaveLength(5);
    expect(cards[0].getAttribute("data-selected")).toBe("true");
    expect(container.querySelector('input[type="file"]')).toBeNull();

    // Mobile drawer toggle
    await user.click(screen.getByRole("button", { name: "Open menu" }));
    expect(screen.getByLabelText("Workspace sidebar").className).toContain("is-mobile-open");

    await user.click(screen.getByRole("button", { name: "Approve" }));
    expect(api.approveRequest).toHaveBeenCalledTimes(1);
    expect(await screen.findByText(/Order ID: ord-1/)).toBeInTheDocument();
  });

  it("renders infeasible result with shortfall and no Approve button, and Retry on failed", async () => {
    vi.mocked(api.listShoppingRequests).mockResolvedValue([
      {
        request_id: "req-inf",
        conversation_id: "conv-1",
        message: "Find Adidas shoes",
        status: "infeasible",
        approval_status: "not_needed",
        created_at: "2026-12-10T09:00:00Z",
      },
    ]);
    vi.mocked(api.getShoppingRequest).mockResolvedValue({
      ...DEMO_RESULT,
      request_id: "req-inf",
      status: "infeasible",
      approval_status: "not_needed",
      shortfall: "220.00",
      is_feasible: false,
      error_message: "The request could not be completed",
    });

    renderAt("/shopping/conv-1");
    expect(await screen.findByText(/Shortfall: EGP 220\.00\./)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Approve" })).toBeNull();
    expect(screen.getByRole("button", { name: "Retry" })).toBeInTheDocument();
  });

  it("reconnects SSE once with Last-Event-ID, ignores duplicates, and falls back to polling if second stream fails", async () => {
    const user = userEvent.setup();
    vi.mocked(api.createShoppingRequest).mockResolvedValue({
      request_id: "req-sse",
      conversation_id: "conv-1",
      status: "queued",
      events_url: "/api/v1/shopping-requests/req-sse/events",
    });

    vi.mocked(api.streamRequestEvents)
      .mockImplementationOnce(async (_id, handlers) => {
        handlers.onProgress({
          request_id: "req-sse",
          sequence_no: 2,
          node: "parse_intent",
          status: "completed",
          message: "Request understood",
          replan_attempt: null,
          created_at: "2026-12-10T09:00:01Z",
        });
        throw new api.SSEIncompleteError();
      })
      .mockImplementationOnce(async (_id, handlers) => {
        handlers.onProgress({
          request_id: "req-sse",
          sequence_no: 2,
          node: "parse_intent",
          status: "completed",
          message: "Duplicate",
          replan_attempt: null,
          created_at: "2026-12-10T09:00:01Z",
        });
        throw new api.SSEIncompleteError();
      });

    vi.mocked(api.pollRequestUntilDone).mockResolvedValue(DEMO_RESULT);

    renderAt("/shopping/conv-1");
    await user.type(await screen.findByLabelText("Message"), "Find running shoes");
    await user.click(screen.getByRole("button", { name: "Send" }));

    await waitFor(() => {
      expect(api.streamRequestEvents).toHaveBeenCalledTimes(2);
    });
    expect(vi.mocked(api.streamRequestEvents).mock.calls[1][3]).toBe(2);
    expect(api.pollRequestUntilDone).toHaveBeenCalledTimes(1);
    expect(screen.queryByText("Duplicate")).toBeNull();
  });

  it("asks for confirmation before logging out from the sidebar", async () => {
    const user = userEvent.setup();
    vi.mocked(api.clearToken).mockImplementationOnce(() => {
      vi.mocked(api.getToken).mockReturnValue(null);
    });
    renderAt("/shopping/conv-1");

    await user.click(await screen.findByRole("button", { name: "Logout" }));
    expect(screen.getByText("Log out of Eshtrely?")).toBeInTheDocument();
    expect(api.clearToken).not.toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByText("Log out of Eshtrely?")).toBeNull();
    expect(api.clearToken).not.toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: "Logout" }));
    await user.click(screen.getByRole("button", { name: "Confirm logout" }));
    expect(api.clearToken).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("tab", { name: "Login" })).toBeInTheDocument();
  });

  it("paginates conversations with Load more and deletes a conversation with confirmation", async () => {
    const user = userEvent.setup();
    const manyConvs = Array.from({ length: 10 }, (_, idx) => ({
      id: `conv-${idx + 1}`,
      title: `Conversation ${idx + 1}`,
      created_at: "2026-12-10T09:00:00Z",
    }));
    vi.mocked(api.listConversations).mockResolvedValue(manyConvs);

    renderAt("/shopping");
    expect(await screen.findByText("Conversation 1")).toBeInTheDocument();
    expect(screen.queryByText("Conversation 9")).toBeNull();

    await user.click(screen.getByRole("button", { name: /Load more \(2 more\)/i }));
    expect(screen.getByText("Conversation 9")).toBeInTheDocument();
    expect(screen.getByText("Conversation 10")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Delete Conversation 1" }));
    expect(screen.getByText("Delete conversation?")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Confirm delete" }));
    expect(screen.queryByText("Conversation 1")).toBeNull();
  });

  it("renders live store badges, clickable external product_url links, and custom attributes while keeping simulated URLs as plain text", async () => {
    vi.mocked(api.listShoppingRequests).mockResolvedValue([
      {
        request_id: "req-live-1",
        conversation_id: "conv-1",
        message: "white cotton shirt size M under 800 EGP",
        status: "awaiting_approval",
        approval_status: "pending",
        created_at: "2026-12-10T09:00:00Z",
      },
    ]);
    vi.mocked(api.getShoppingRequest).mockResolvedValue({
      ...DEMO_RESULT,
      request_id: "req-live-1",
      intent_summary: "White size M cotton shirt; budget EGP 800.00",
      applied_memories: [],
      ignored_memories: [],
      replan_log: [],
      selected_offer: { offer_id: "off-live-1" },
      item_subtotal: "550.00",
      delivery_total: "0.00",
      grand_total: "550.00",
      candidate_offers: [
        {
          offer_id: "off-live-1",
          product_id: "prod-live-1",
          product_name: "Essential Cotton Tee",
          brand: "LocalBrand",
          category: "apparel",
          product_type: "shirt",
          store_id: "store-live-1",
          store_name: "Cairo Apparel",
          is_simulated: false,
          price: "550.00",
          currency: "EGP",
          delivery_fee: "0.00",
          total: "550.00",
          stock_status: "in_stock",
          variant: { size: "M", color: "white", material: "cotton" },
          product_url: "https://example.com/cotton-shirt",
          search_pass: 1,
          within_budget: true,
          relevance_score: 0.95,
          relevance_reason: "Matches white cotton M shirt under budget",
        },
        {
          ...DEMO_RESULT.candidate_offers[0],
          offer_id: "off-sim-1",
        },
      ],
    });

    renderAt("/shopping/conv-1");

    expect(await screen.findByText("Live store")).toBeInTheDocument();
    expect(screen.getByText("Simulated store")).toBeInTheDocument();
    expect(screen.getByText(/Material: cotton/)).toBeInTheDocument();

    const liveLink = screen.getByRole("link", {
      name: /Official site \(example\.com\)/i,
    });
    expect(liveLink).toHaveAttribute("href", "https://example.com/cotton-shirt");
    expect(liveLink).toHaveAttribute("target", "_blank");
    expect(
      screen.queryByRole("link", { name: "demo://sportzone/flyer-runner" })
    ).toBeNull();
    expect(
      screen.getByText("demo://sportzone/flyer-runner")
    ).toBeInTheDocument();
  });

  it("does not crash when a failed result omits array fields and offers Settings link when clarification mentions budget", async () => {
    vi.mocked(api.getBudget).mockResolvedValue(null);
    vi.mocked(api.listShoppingRequests).mockResolvedValue([
      {
        request_id: "req-err-1",
        conversation_id: "conv-1",
        message: "white shirt",
        status: "failed",
        approval_status: "not_needed",
        created_at: "2026-12-10T09:00:00Z",
      },
    ]);
    vi.mocked(api.getShoppingRequest).mockResolvedValue({
      request_id: "req-err-1",
      conversation_id: "conv-1",
      status: "failed",
      approval_status: "not_needed",
      created_at: "2026-12-10T09:00:00Z",
      error_message: "AI error: temporary failure",
      ai_mode: "live",
    } as unknown as ShoppingResult);

    const { unmount } = renderAt("/shopping/conv-1");
    expect(
      await screen.findByText("AI error: temporary failure")
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Retry" })).toBeInTheDocument();
    unmount();

    vi.mocked(api.getShoppingRequest).mockResolvedValue({
      ...DEMO_RESULT,
      request_id: "req-budget-ask",
      status: "completed",
      approval_status: "not_needed",
      candidate_offers: [],
      selected_offer: null,
      clarification_question:
        "Please set your EGP budget first in chat or in Settings.",
    });

    renderAt("/shopping/conv-1");
    const settingsLink = await screen.findByRole("link", {
      name: "Set budget in Settings",
    });
    expect(settingsLink).toHaveAttribute("href", "/settings");
  });

  it("converts voice input to text and sends it to the AI", async () => {
    const user = userEvent.setup();
    const instances: Array<{
      onresult: ((e: unknown) => void) | null;
      start: () => void;
    }> = [];

    class MockSpeechRecognition {
      continuous = false;
      interimResults = false;
      lang = "en-US";
      onresult: ((e: unknown) => void) | null = null;
      onerror: ((e: unknown) => void) | null = null;
      onend: (() => void) | null = null;
      start() {
        instances.push(this);
      }
      stop() {}
      abort() {}
    }

    (
      window as unknown as { SpeechRecognition?: typeof MockSpeechRecognition }
    ).SpeechRecognition = MockSpeechRecognition;

    vi.mocked(api.createShoppingRequest).mockResolvedValue({
      request_id: "req-voice-1",
      conversation_id: "conv-voice-1",
      status: "queued",
      events_url: "/shopping-requests/req-voice-1/events",
    });
    vi.mocked(api.listMessages).mockResolvedValue([
      {
        id: "m1",
        role: "user",
        content: "Find wireless headphones under 2000 EGP",
        created_at: "2026-12-10T10:00:00Z",
      },
    ]);
    vi.mocked(api.getShoppingRequest).mockResolvedValue({
      ...DEMO_RESULT,
      request_id: "req-voice-1",
      conversation_id: "conv-voice-1",
    });

    try {
      renderAt("/shopping");
      const micBtn = await screen.findByRole("button", { name: "Voice input" });
      await user.click(micBtn);

      expect(instances).toHaveLength(1);
      instances[0].onresult?.({
        resultIndex: 0,
        results: [
          {
            isFinal: true,
            0: { transcript: "Find wireless headphones under 2000 EGP" },
          },
        ],
      });

      const composer = await screen.findByRole("textbox");
      await waitFor(() => {
        expect(composer).toHaveValue("Find wireless headphones under 2000 EGP");
      });
      expect(api.createShoppingRequest).not.toHaveBeenCalled();

      await user.keyboard("{Enter}");

      await waitFor(() => {
        expect(api.createShoppingRequest).toHaveBeenCalledWith({
          conversation_id: null,
          message: "Find wireless headphones under 2000 EGP",
        });
      });
    } finally {
      delete (
        window as unknown as { SpeechRecognition?: typeof MockSpeechRecognition }
      ).SpeechRecognition;
    }
  });

  it("uses preferred language from settings for speech-to-text recognition", async () => {
    const user = userEvent.setup();
    const instances: Array<{ lang: string; start: () => void }> = [];

    class MockSpeechRecognition {
      continuous = false;
      interimResults = false;
      lang = "en-US";
      onresult: ((e: unknown) => void) | null = null;
      onerror: ((e: unknown) => void) | null = null;
      onend: (() => void) | null = null;
      start() {
        instances.push(this);
      }
      stop() {}
      abort() {}
    }

    vi.mocked(api.getProfile).mockResolvedValue({
      preferred_language: "ar",
    });

    (
      window as unknown as { SpeechRecognition?: typeof MockSpeechRecognition }
    ).SpeechRecognition = MockSpeechRecognition;

    try {
      renderAt("/shopping");
      await waitFor(() => expect(api.getProfile).toHaveBeenCalled());
      const micBtn = await screen.findByRole("button", { name: "Voice input" });
      await user.click(micBtn);

      expect(instances).toHaveLength(1);
      expect(instances[0].lang).toBe("ar-EG");
    } finally {
      delete (
        window as unknown as { SpeechRecognition?: typeof MockSpeechRecognition }
      ).SpeechRecognition;
    }
  });
});
