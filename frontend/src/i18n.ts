import type { Profile } from "./types";

export type PreferredLanguage = Profile["preferred_language"];

const ARABIC_DIGITS = ["٠", "١", "٢", "٣", "٤", "٥", "٦", "٧", "٨", "٩"];

export function toArabicDigits(value: string | number): string {
  return String(value).replace(/\d/g, (d) => ARABIC_DIGITS[Number(d)]);
}

export function formatLocalizedNumber(
  value: string | number,
  language: PreferredLanguage = "en"
): string {
  const str = String(value);
  return language === "ar" ? toArabicDigits(str) : str;
}

export interface StoreComparisonStrings {
  brandName: string;
  storeComparison: string;
  offersCount: (count: number) => string;
  withinBudget: string;
  overBudget: string;
  selected: string;
  chosenCheck: string;
  chooseOption: string;
  liveStore: string;
  simulatedStore: string;
  price: string;
  delivery: string;
  total: string;
  stock: string;
  preferredBrandSearch: string;
  broadenedSearch: string;
  officialSite: (host: string) => string;
  basketSummary: string;
  itemSubtotal: string;
  grandTotal: string;
  budgetLimit: string;
  projectedRemaining: string;
  noPurchaseApproved: string;
  shortfall: string;
  simulatedPurchaseNote: string;
  processing: string;
  approve: string;
  reject: string;
  basketRejected: string;
  simulatedOrderPlaced: string;
  orderId: string;
  budgetRemaining: string;
  viewOrderHistory: string;
  memoryUsed: string;
  relaxed: string;
  usedPreferences: string;
  notUsedForRequest: string;
  remainingBudget: string;
  budgetLeft: string;
}

const TEXT_BY_LANG: Record<PreferredLanguage, StoreComparisonStrings> = {
  en: {
    brandName: "Eshtrely",
    storeComparison: "Store Comparison",
    offersCount: (n) => `${n} offers`,
    withinBudget: "Within budget",
    overBudget: "Over budget",
    selected: "Selected",
    chosenCheck: "Selected ✓",
    chooseOption: "Choose option",
    liveStore: "Live store",
    simulatedStore: "Simulated store",
    price: "Price",
    delivery: "Delivery",
    total: "Total",
    stock: "Stock",
    preferredBrandSearch: "Preferred-brand search",
    broadenedSearch: "Broadened search",
    officialSite: (host) => `Official site (${host}) ↗`,
    basketSummary: "Basket Summary",
    itemSubtotal: "Item subtotal",
    grandTotal: "Grand total",
    budgetLimit: "Budget limit",
    projectedRemaining: "Projected remaining",
    noPurchaseApproved: "No purchase can be approved within this budget.",
    shortfall: "Shortfall",
    simulatedPurchaseNote: "Simulated purchase — no real payment",
    processing: "Processing...",
    approve: "Approve",
    reject: "Reject",
    basketRejected: "Basket rejected. No order was placed and no budget was spent.",
    simulatedOrderPlaced: "Simulated order placed",
    orderId: "Order ID",
    budgetRemaining: "Budget remaining",
    viewOrderHistory: "View order history",
    memoryUsed: "Memory used",
    relaxed: "Relaxed",
    usedPreferences: "Used your saved preferences",
    notUsedForRequest: "Not used for this request",
    remainingBudget: "Remaining budget",
    budgetLeft: "Budget left",
  },
  ar: {
    brandName: "اشتريلي",
    storeComparison: "مقارنة المتاجر",
    offersCount: (n) => `${toArabicDigits(n)} عروض`,
    withinBudget: "في الميزانية",
    overBudget: "أعلى من الميزانية",
    selected: "مختار",
    chosenCheck: "تم الاختيار ✓",
    chooseOption: "اختار العرض ده",
    liveStore: "متجر مباشر",
    simulatedStore: "متجر تجريبي",
    price: "السعر",
    delivery: "التوصيل",
    total: "الإجمالي",
    stock: "المتوفر",
    preferredBrandSearch: "بحث بالماركة المفضلة",
    broadenedSearch: "بحث شامل",
    officialSite: (host) => `الموقع الرسمي (${host}) ↗`,
    basketSummary: "ملخص السلة",
    itemSubtotal: "سعر المنتج",
    grandTotal: "الإجمالي كله",
    budgetLimit: "حد الميزانية",
    projectedRemaining: "الباقي المتوقع",
    noPurchaseApproved: "مش هينفع نوافق على الشراء ده تحت الميزانية الحالية.",
    shortfall: "الفرق",
    simulatedPurchaseNote: "شراء تجريبي — مفيش دفع حقيقي",
    processing: "ثواني بنفذ...",
    approve: "تمام، موافق",
    reject: "لأ، الغي",
    basketRejected: "اتلغت السلة. مفيش طلب اتعمل ولا حاجة اتخصمت.",
    simulatedOrderPlaced: "الطلب التجريبي اتسجل تمام",
    orderId: "رقم الطلب",
    budgetRemaining: "الميزانية المتبقية",
    viewOrderHistory: "عرض سجل الطلبات",
    memoryUsed: "التفضيلات المستخدمة",
    relaxed: "تم تخفيف",
    usedPreferences: "تم استخدام تفضيلاتك المحفوظة",
    notUsedForRequest: "لم يُستخدم لهذا الطلب",
    remainingBudget: "الميزانية المتبقية",
    budgetLeft: "المتبقي",
  },
  fr: {
    brandName: "Eshtrely",
    storeComparison: "Comparaison des magasins",
    offersCount: (n) => `${n} offres`,
    withinBudget: "Dans le budget",
    overBudget: "Hors budget",
    selected: "Sélectionné",
    chosenCheck: "Sélectionné ✓",
    chooseOption: "Choisir cette option",
    liveStore: "Magasin en ligne",
    simulatedStore: "Magasin simulé",
    price: "Prix",
    delivery: "Livraison",
    total: "Total",
    stock: "Stock",
    preferredBrandSearch: "Recherche marque préférée",
    broadenedSearch: "Recherche élargie",
    officialSite: (host) => `Site officiel (${host}) ↗`,
    basketSummary: "Résumé du panier",
    itemSubtotal: "Sous-total",
    grandTotal: "Total général",
    budgetLimit: "Plafond du budget",
    projectedRemaining: "Reste estimé",
    noPurchaseApproved: "Aucun achat ne peut être approuvé avec ce budget.",
    shortfall: "Manque",
    simulatedPurchaseNote: "Achat simulé — aucun paiement réel",
    processing: "Traitement...",
    approve: "Approuver",
    reject: "Rejeter",
    basketRejected: "Panier rejeté. Aucune commande passée.",
    simulatedOrderPlaced: "Commande simulée passée",
    orderId: "ID commande",
    budgetRemaining: "Budget restant",
    viewOrderHistory: "Voir l'historique des commandes",
    memoryUsed: "Préférences utilisées",
    relaxed: "Assoupli",
    usedPreferences: "Préférences enregistrées utilisées",
    notUsedForRequest: "Non utilisé pour cette demande",
    remainingBudget: "Budget restant",
    budgetLeft: "Budget restant",
  },
  de: {
    brandName: "Eshtrely",
    storeComparison: "Shop-Vergleich",
    offersCount: (n) => `${n} Angebote`,
    withinBudget: "Im Budget",
    overBudget: "Über dem Budget",
    selected: "Ausgewählt",
    chosenCheck: "Ausgewählt ✓",
    chooseOption: "Option wählen",
    liveStore: "Live-Shop",
    simulatedStore: "Simulierter Shop",
    price: "Preis",
    delivery: "Lieferung",
    total: "Gesamt",
    stock: "Bestand",
    preferredBrandSearch: "Suche nach Lieblingsmarke",
    broadenedSearch: "Erweiterte Suche",
    officialSite: (host) => `Offizielle Website (${host}) ↗`,
    basketSummary: "Warenkorb-Übersicht",
    itemSubtotal: "Zwischensumme",
    grandTotal: "Gesamtsumme",
    budgetLimit: "Budgetlimit",
    projectedRemaining: "Voraussichtlicher Rest",
    noPurchaseApproved: "Kein Kauf innerhalb dieses Budgets möglich.",
    shortfall: "Fehlbetrag",
    simulatedPurchaseNote: "Simulierter Kauf — keine echte Zahlung",
    processing: "Wird verarbeitet...",
    approve: "Genehmigen",
    reject: "Ablehnen",
    basketRejected: "Warenkorb abgelehnt. Keine Bestellung aufgegeben.",
    simulatedOrderPlaced: "Simulierte Bestellung aufgegeben",
    orderId: "Bestell-ID",
    budgetRemaining: "Verbleibendes Budget",
    viewOrderHistory: "Bestellverlauf anzeigen",
    memoryUsed: "Verwendete Präferenzen",
    relaxed: "Gelockert",
    usedPreferences: "Gespeicherte Präferenzen verwendet",
    notUsedForRequest: "Für diese Anfrage nicht verwendet",
    remainingBudget: "Verbleibendes Budget",
    budgetLeft: "Restbudget",
  },
  ja: {
    brandName: "Eshtrely",
    storeComparison: "ストア比較",
    offersCount: (n) => `${n}件のオファー`,
    withinBudget: "予算内",
    overBudget: "予算オーバー",
    selected: "選択中",
    chosenCheck: "選択済み ✓",
    chooseOption: "これを選ぶ",
    liveStore: "実在ストア",
    simulatedStore: "シミュレート店",
    price: "価格",
    delivery: "送料",
    total: "合計",
    stock: "在庫",
    preferredBrandSearch: "希望ブランド検索",
    broadenedSearch: "拡張検索",
    officialSite: (host) => `公式サイト (${host}) ↗`,
    basketSummary: "バスケット概要",
    itemSubtotal: "商品小計",
    grandTotal: "総合計",
    budgetLimit: "予算上限",
    projectedRemaining: "注文後残高見込み",
    noPurchaseApproved: "この予算内で承認できる購入はありません。",
    shortfall: "不足額",
    simulatedPurchaseNote: "シミュレート購入 — 実際の支払いはありません",
    processing: "処理中...",
    approve: "承認",
    reject: "却下",
    basketRejected: "バスケットが却下されました。注文は確定していません。",
    simulatedOrderPlaced: "シミュレート注文完了",
    orderId: "注文ID",
    budgetRemaining: "残りの予算",
    viewOrderHistory: "注文履歴を見る",
    memoryUsed: "使用した設定",
    relaxed: "緩和した条件",
    usedPreferences: "保存された設定を使用しました",
    notUsedForRequest: "今回の検索では未使用",
    remainingBudget: "残りの予算",
    budgetLeft: "予算残高",
  },
};

export function getUiText(
  language: PreferredLanguage = "en"
): StoreComparisonStrings {
  return TEXT_BY_LANG[language] ?? TEXT_BY_LANG.en;
}

export interface SiteText {
  newConversation: string;
  ready: string;
  searchConversations: string;
  pinned: string;
  recent: string;
  aiMemories: string;
  manageMemories: string;
  cart: string;
  orders: string;
  settings: string;
  logout: string;
  cancel: string;
  confirmLogout: string;
  logoutTitle: string;
  logoutBody: string;
  deleteConvTitle: string;
  confirmDelete: string;
  cartTitle: string;
  cartSubtitle: string;
  cartEmpty: string;
  backToShopping: string;
  subtotal: string;
  checkoutSummary: string;
  editSettings: string;
  paymentMethod: string;
  cashOnDelivery: string;
  creditCardFuture: string;
  deliveryDetails: string;
  missingDelivery: string;
  cartGrandTotal: string;
  completePurchase: string;
  completingPurchase: string;
  checkOutFirst: string;
  remove: string;
  openStoreLink: string;
  purchaseCompleted: string;
  deliveringTo: string;
  ordersTitle: string;
  ordersSubtitle: string;
  noOrdersYet: string;
  settingsTitle: string;
  settingsSubtitle: string;
  settingsSectionTitle?: string;
  languageSection: string;
  preferredLangLabel: string;
  languageHelper: string;
  languageSaved: string;
  themeSection: string;
  budgetSection: string;
  deliverySection: string;
  saveDelivery: string;
  yourConversations: string;
  noConversationsYet: string;
  allPinned: string;
  noMatchingConvs: string;
  loadingMemories: string;
  noMemoriesYet: string;
  requiredTag: string;
  preferredTag: string;
  deliveryLabel: string;
  totalLabel: string;
  thinkingLabel: string;
  listeningLabel: string;
  composerPlaceholder: string;
  welcomeHeading: string;
  setOptionalBudget: string;
  viewCart: string;
  specsLabel: string;
  searchLabel: string;
  loadingConversation: string;
}

const EN_SITE_TEXT: SiteText = {
  newConversation: "New conversation",
  ready: "Ready...",
  searchConversations: "Search conversations...",
  pinned: "Pinned",
  recent: "Recent",
  aiMemories: "Your AI Memories",
  manageMemories: "Manage memories",
  cart: "Cart",
  orders: "Orders",
  settings: "Settings",
  logout: "Logout",
  cancel: "Cancel",
  confirmLogout: "Confirm logout",
  logoutTitle: "Log out of Eshtrely?",
  logoutBody: "You will need to sign in again to access your conversations and saved memories.",
  deleteConvTitle: "Delete conversation?",
  confirmDelete: "Confirm delete",
  cartTitle: "Shopping Cart",
  cartSubtitle: "Approved items grouped by store",
  cartEmpty: "Your cart is empty. Approve a product in chat to add it here.",
  backToShopping: "Back to Shopping",
  subtotal: "Subtotal",
  checkoutSummary: "Checkout Summary",
  editSettings: "Edit payment & delivery in Settings",
  paymentMethod: "Payment method",
  cashOnDelivery: "Cash on Delivery",
  creditCardFuture: "Credit Card (Future feature)",
  deliveryDetails: "Delivery details",
  missingDelivery: "Missing address, phone, or zip code",
  cartGrandTotal: "Cart grand total",
  completePurchase: "Complete Purchase",
  completingPurchase: "Completing purchase...",
  checkOutFirst: "Check out this product first",
  remove: "Remove",
  openStoreLink: "Open store link",
  purchaseCompleted: "Purchase completed!",
  deliveringTo: "Delivering to",
  ordersTitle: "Order History",
  ordersSubtitle: "All your approved and placed orders",
  noOrdersYet: "No orders yet. Start shopping in chat and approve a basket.",
  settingsTitle: "Settings",
  settingsSubtitle: "Manage your language, theme, budget, and delivery details",
  languageSection: "Language",
  preferredLangLabel: "Preferred AI & website language",
  languageHelper: "Changes both the Eshtrely website interface and AI assistant responses.",
  languageSaved: "Preferred language saved.",
  themeSection: "Appearance",
  budgetSection: "Budget",
  deliverySection: "Delivery & Checkout Details",
  saveDelivery: "Save Delivery & Payment Settings",
  yourConversations: "Your conversations",
  noConversationsYet: "No conversations yet.",
  allPinned: "All conversations are pinned.",
  noMatchingConvs: "No matching conversations.",
  loadingMemories: "Loading memories...",
  noMemoriesYet: "No saved memories yet. Ask the AI to remember a preference.",
  requiredTag: "Required",
  preferredTag: "Preferred",
  deliveryLabel: "Delivery",
  totalLabel: "total",
  thinkingLabel: "Thinking...",
  listeningLabel: "Listening... speak now",
  composerPlaceholder: "What are you looking for today?",
  welcomeHeading: "Welcome to Eshtrely!",
  setOptionalBudget: "Set optional budget",
  viewCart: "View Cart",
  specsLabel: "Specs",
  searchLabel: "Search",
  loadingConversation: "Loading conversation...",
};

const AR_EG_SITE_TEXT: Partial<SiteText> = {
  newConversation: "محادثة جديدة",
  ready: "جاهز...",
  searchConversations: "دور في المحادثات...",
  pinned: "المثبتة",
  recent: "الأخيرة",
  aiMemories: "ذكريات الذكاء الاصطناعي",
  manageMemories: "إدارة التفضيلات",
  cart: "السلة",
  orders: "الطلبات",
  settings: "الإعدادات",
  logout: "تسجيل الخروج",
  cancel: "إلغاء",
  confirmLogout: "تأكيد الخروج",
  logoutTitle: "تخرج من اشتريلي؟",
  logoutBody: "هتحتاج تسجل دخول تاني عشان تشوف محادثاتك وتفضيلاتك.",
  deleteConvTitle: "تمسح المحادثة؟",
  confirmDelete: "تأكيد الحذف",
  cartTitle: "سلة المشتريات",
  cartSubtitle: "المنتجات اللي وافقت عليها متجمعة حسب المتجر",
  cartEmpty: "سلتك فاضية دلوقتي. وافق على أي منتج في الشات وهينزل هنا.",
  backToShopping: "ارجع للتسوق",
  subtotal: "المجموع الفرعي",
  checkoutSummary: "ملخص الدفع والتوصيل",
  editSettings: "تعديل الدفع والعنوان من الإعدادات",
  paymentMethod: "طريقة الدفع",
  cashOnDelivery: "الدفع عند الاستلام (كاش)",
  creditCardFuture: "بطاقة ائتمان (ميزة قادمة)",
  deliveryDetails: "بيانات التوصيل",
  missingDelivery: "ناقص العنوان أو رقم التليفون أو الرمز البريدي",
  cartGrandTotal: "إجمالي السلة كله",
  completePurchase: "تأكيد الشراء كله",
  completingPurchase: "بنأكد الطلب...",
  checkOutFirst: "اشتري المنتج ده الأول",
  remove: "امسح",
  openStoreLink: "افتح لينك المتجر",
  purchaseCompleted: "تم تأكيد الشراء بنجاح!",
  deliveringTo: "التوصيل لـ",
  ordersTitle: "سجل الطلبات",
  ordersSubtitle: "كل الطلبات اللي وافقت عليها واتسجلت",
  noOrdersYet: "مفيش طلبات لسه. ابدأ شات التسوق ووافق على أي عرض.",
  settingsTitle: "الإعدادات",
  settingsSubtitle: "ظبط اللغة، المظهر، الميزانية، وبيانات التوصيل",
  languageSection: "اللغة",
  preferredLangLabel: "اللغة المفضلة للموقع والمساعد الذكي",
  languageHelper: "بيغيّر لغة الموقع كله وكمان لغة كلام المساعد الذكي بالمصري.",
  languageSaved: "تم حفظ اللغة المفضلة.",
  themeSection: "المظهر",
  budgetSection: "الميزانية",
  deliverySection: "بيانات التوصيل والدفع",
  saveDelivery: "حفظ بيانات التوصيل والدفع",
  yourConversations: "محادثاتك",
  noConversationsYet: "مفيش محادثات لسه.",
  allPinned: "كل المحادثات متثبتة.",
  noMatchingConvs: "مفيش محادثات مطابقة.",
  loadingMemories: "بنحمّل التفضيلات...",
  noMemoriesYet: "مفيش تفضيلات محفوظة لسه. قول للمساعد يفتكر تفضيلاتك.",
  requiredTag: "أساسي",
  preferredTag: "مفضل",
  deliveryLabel: "التوصيل",
  totalLabel: "إجمالي",
  thinkingLabel: "بيفكر...",
  listeningLabel: "بيسمعك... اتكلم دلوقتي",
  composerPlaceholder: "عايز تدور على إيه النهاردة؟",
  welcomeHeading: "أهلاً بيك في اشتريلي!",
  setOptionalBudget: "تحديد ميزانية (اختياري)",
  viewCart: "شوف السلة",
  specsLabel: "المواصفات",
  searchLabel: "البحث",
  loadingConversation: "بنحمّل المحادثة...",
};

const FR_SITE_TEXT: Partial<SiteText> = {
  newConversation: "Nouvelle conversation",
  ready: "Prêt...",
  searchConversations: "Rechercher des conversations...",
  pinned: "Épinglées",
  recent: "Récentes",
  aiMemories: "Vos préférences IA",
  manageMemories: "Gérer les préférences",
  cart: "Panier",
  orders: "Commandes",
  settings: "Paramètres",
  logout: "Déconnexion",
  cancel: "Annuler",
  confirmLogout: "Confirmer la déconnexion",
  logoutTitle: "Se déconnecter d'Eshtrely ?",
  logoutBody: "Vous devrez vous reconnecter pour accéder à vos conversations et préférences.",
  deleteConvTitle: "Supprimer la conversation ?",
  confirmDelete: "Confirmer la suppression",
  cartTitle: "Panier",
  cartSubtitle: "Articles approuvés regroupés par magasin",
  cartEmpty: "Votre panier est vide. Approuvez un produit dans le chat pour l'ajouter ici.",
  backToShopping: "Retour aux achats",
  subtotal: "Sous-total",
  checkoutSummary: "Résumé de la commande",
  editSettings: "Modifier paiement & livraison dans Paramètres",
  paymentMethod: "Mode de paiement",
  cashOnDelivery: "Paiement à la livraison",
  creditCardFuture: "Carte bancaire (bientôt disponible)",
  deliveryDetails: "Détails de livraison",
  missingDelivery: "Adresse, téléphone ou code postal manquant",
  cartGrandTotal: "Total du panier",
  completePurchase: "Finaliser l'achat",
  completingPurchase: "Finalisation...",
  checkOutFirst: "Commander ce produit en premier",
  remove: "Supprimer",
  openStoreLink: "Ouvrir le lien du magasin",
  purchaseCompleted: "Achat terminé !",
  deliveringTo: "Livraison à",
  ordersTitle: "Historique des commandes",
  ordersSubtitle: "Toutes vos commandes approuvées et passées",
  noOrdersYet: "Aucune commande pour le moment.",
  settingsTitle: "Paramètres",
  settingsSubtitle: "Gérez la langue, l'apparence, le budget et la livraison",
  languageSection: "Langue",
  preferredLangLabel: "Langue préférée du site et de l'IA",
  languageHelper: "Modifie l'interface du site Eshtrely et les réponses de l'assistant IA.",
  languageSaved: "Langue préférée enregistrée.",
  themeSection: "Apparence",
  budgetSection: "Budget",
  deliverySection: "Livraison & Paiement",
  saveDelivery: "Enregistrer livraison & paiement",
  yourConversations: "Vos conversations",
  noConversationsYet: "Aucune conversation pour le moment.",
  allPinned: "Toutes les conversations sont épinglées.",
  noMatchingConvs: "Aucune conversation correspondante.",
  loadingMemories: "Chargement des préférences...",
  noMemoriesYet: "Aucune préférence enregistrée.",
  requiredTag: "Requis",
  preferredTag: "Préféré",
  deliveryLabel: "Livraison",
  totalLabel: "total",
  thinkingLabel: "Réflexion...",
  listeningLabel: "Écoute... parlez maintenant",
  composerPlaceholder: "Que recherchez-vous aujourd'hui ?",
  welcomeHeading: "Bienvenue sur Eshtrely !",
  setOptionalBudget: "Définir un budget (optionnel)",
  viewCart: "Voir le panier",
  specsLabel: "Caractéristiques",
  searchLabel: "Recherche",
  loadingConversation: "Chargement de la conversation...",
};

const DE_SITE_TEXT: Partial<SiteText> = {
  newConversation: "Neuer Chat",
  ready: "Bereit...",
  searchConversations: "Chats durchsuchen...",
  pinned: "Angepinnt",
  recent: "Zuletzt",
  aiMemories: "Deine KI-Einstellungen",
  manageMemories: "Einstellungen verwalten",
  cart: "Warenkorb",
  orders: "Bestellungen",
  settings: "Einstellungen",
  logout: "Abmelden",
  cancel: "Abbrechen",
  confirmLogout: "Abmeldung bestätigen",
  logoutTitle: "Von Eshtrely abmelden?",
  logoutBody: "Du musst dich erneut anmelden, um auf deine Chats und Einstellungen zuzugreifen.",
  deleteConvTitle: "Chat löschen?",
  confirmDelete: "Löschen bestätigen",
  cartTitle: "Warenkorb",
  cartSubtitle: "Genehmigte Artikel nach Shop gruppiert",
  cartEmpty: "Dein Warenkorb ist leer. Genehmige ein Produkt im Chat, um es hier hinzuzufügen.",
  backToShopping: "Zurück zum Einkaufen",
  subtotal: "Zwischensumme",
  checkoutSummary: "Bestellübersicht",
  editSettings: "Zahlung & Lieferung in Einstellungen bearbeiten",
  paymentMethod: "Zahlungsmethode",
  cashOnDelivery: "Barzahlung bei Lieferung",
  creditCardFuture: "Kreditkarte (bald verfügbar)",
  deliveryDetails: "Lieferdetails",
  missingDelivery: "Adresse, Telefonnummer oder PLZ fehlt",
  cartGrandTotal: "Gesamtsumme",
  completePurchase: "Kauf abschließen",
  completingPurchase: "Wird abgeschlossen...",
  checkOutFirst: "Dieses Produkt zuerst kaufen",
  remove: "Entfernen",
  openStoreLink: "Shop-Link öffnen",
  purchaseCompleted: "Kauf abgeschlossen!",
  deliveringTo: "Lieferung an",
  ordersTitle: "Bestellverlauf",
  ordersSubtitle: "Alle deine genehmigten Bestellungen",
  noOrdersYet: "Noch keine Bestellungen vorhanden.",
  settingsTitle: "Einstellungen",
  settingsSubtitle: "Sprache, Design, Budget und Lieferdetails verwalten",
  languageSection: "Sprache",
  preferredLangLabel: "Bevorzugte Website- & KI-Sprache",
  languageHelper: "Ändert sowohl die Eshtrely-Oberfläche als auch die Antworten der KI.",
  languageSaved: "Bevorzugte Sprache gespeichert.",
  themeSection: "Darstellung",
  budgetSection: "Budget",
  deliverySection: "Lieferung & Zahlung",
  saveDelivery: "Lieferung & Zahlung speichern",
  yourConversations: "Deine Chats",
  noConversationsYet: "Noch keine Chats.",
  allPinned: "Alle Chats sind angepinnt.",
  noMatchingConvs: "Keine passenden Chats.",
  loadingMemories: "Lade Einstellungen...",
  noMemoriesYet: "Noch keine gespeicherten Vorlieben.",
  requiredTag: "Erforderlich",
  preferredTag: "Bevorzugt",
  deliveryLabel: "Lieferung",
  totalLabel: "Gesamt",
  thinkingLabel: "Denkt nach...",
  listeningLabel: "Hört zu... bitte sprechen",
  composerPlaceholder: "Wonach suchst du heute?",
  welcomeHeading: "Willkommen bei Eshtrely!",
  setOptionalBudget: "Optionales Budget festlegen",
  viewCart: "Warenkorb ansehen",
  specsLabel: "Spezifikationen",
  searchLabel: "Suche",
  loadingConversation: "Unterhaltung wird geladen...",
};

const JA_SITE_TEXT: Partial<SiteText> = {
  newConversation: "新しいチャット",
  ready: "準備完了...",
  searchConversations: "チャットを検索...",
  pinned: "ピン留め",
  recent: "最近",
  aiMemories: "AIメモリ設定",
  manageMemories: "設定を管理",
  cart: "カート",
  orders: "注文履歴",
  settings: "設定",
  logout: "ログアウト",
  cancel: "キャンセル",
  confirmLogout: "ログアウト確認",
  logoutTitle: "Eshtrelyからログアウトしますか？",
  logoutBody: "チャットや保存された設定にアクセスするには再ログインが必要です。",
  deleteConvTitle: "チャットを削除しますか？",
  confirmDelete: "削除を確認",
  cartTitle: "ショッピングカート",
  cartSubtitle: "承認された商品をストア別に表示",
  cartEmpty: "カートは空です。チャットで商品を承認するとここに追加されます。",
  backToShopping: "ショッピングに戻る",
  subtotal: "小計",
  checkoutSummary: "注文概要",
  editSettings: "設定で支払い・配送を編集",
  paymentMethod: "支払い方法",
  cashOnDelivery: "代金引換",
  creditCardFuture: "クレジットカード（近日対応）",
  deliveryDetails: "配送先情報",
  missingDelivery: "住所、電話番号、または郵便番号が未入力です",
  cartGrandTotal: "カート合計",
  completePurchase: "購入を確定",
  completingPurchase: "処理中...",
  checkOutFirst: "この商品を先に購入",
  remove: "削除",
  openStoreLink: "ストアを開く",
  purchaseCompleted: "購入が完了しました！",
  deliveringTo: "配送先",
  ordersTitle: "注文履歴",
  ordersSubtitle: "承認・確定された注文一覧",
  noOrdersYet: "注文はまだありません。",
  settingsTitle: "設定",
  settingsSubtitle: "言語、テーマ、予算、配送先を管理",
  languageSection: "言語",
  preferredLangLabel: "ウェブサイトとAIの優先言語",
  languageHelper: "Eshtrelyの画面表示とAIアシスタントの返答言語を変更します。",
  languageSaved: "優先言語を保存しました。",
  themeSection: "外観",
  budgetSection: "予算",
  deliverySection: "配送・支払い設定",
  saveDelivery: "配送・支払い設定を保存",
  yourConversations: "チャット履歴",
  noConversationsYet: "チャットはまだありません。",
  allPinned: "すべてのチャットがピン留めされています。",
  noMatchingConvs: "一致するチャットがありません。",
  loadingMemories: "読み込み中...",
  noMemoriesYet: "保存された設定はありません。",
  requiredTag: "必須",
  preferredTag: "希望",
  deliveryLabel: "配送",
  totalLabel: "合計",
  thinkingLabel: "考え中...",
  listeningLabel: "音声を認識中...",
  composerPlaceholder: "今日は何をお探しですか？",
  welcomeHeading: "Eshtrelyへようこそ！",
  setOptionalBudget: "予算を設定（任意）",
  viewCart: "カートを見る",
  specsLabel: "仕様",
  searchLabel: "検索",
  loadingConversation: "会話を読み込み中...",
};

const SITE_TEXT_BY_LANG: Record<PreferredLanguage, Partial<SiteText>> = {
  en: EN_SITE_TEXT,
  ar: AR_EG_SITE_TEXT,
  fr: FR_SITE_TEXT,
  de: DE_SITE_TEXT,
  ja: JA_SITE_TEXT,
};

export function getSiteText(language: PreferredLanguage = "en"): SiteText {
  return { ...EN_SITE_TEXT, ...(SITE_TEXT_BY_LANG[language] ?? {}) };
}
