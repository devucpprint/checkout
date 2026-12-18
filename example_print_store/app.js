const state = {
  products: [],
  cartLines: [],
  checkout: null,
  order: null
};

const elements = {
  searchInput: document.getElementById("searchInput"),
  catalogGrid: document.getElementById("catalogGrid"),
  cartItems: document.getElementById("cartItems"),
  cartTotals: document.getElementById("cartTotals"),
  checkoutSummary: document.getElementById("checkoutSummary"),
  responseBox: document.getElementById("responseBox"),
  checkoutBtn: document.getElementById("checkoutBtn"),
  completeBtn: document.getElementById("completeBtn"),
  rejectBtn: document.getElementById("rejectBtn"),
  belatedBtn: document.getElementById("belatedBtn")
};

function showResponse(payload) {
  elements.responseBox.textContent = JSON.stringify(payload, null, 2);
}

function isCardItem(itemId) {
  return itemId === "item-business-card-standard" || itemId.startsWith("item-card-");
}

function buildBuyerPrintDescription(product, variant, item, quantity) {
  return {
    schema: "https://example.local/schemas/print/buyer-intent/1.0",
    print_upload: [
      {
        url: `https://buyer.example.local/uploads/${item.id}-${Date.now()}.pdf`,
        expires_at: "2026-12-31T23:59:59Z",
        product_part: "artwork",
        first_page: 0,
        last_page: 1
      }
    ],
    print_product: {
      product_id: product.id,
      selected_variant_id: variant.id,
      paper: variant.supplier_print_description.print_product.paper,
      embossing: variant.supplier_print_description.print_product.embossing,
      color: "4C",
      production_option_id: "opt-production-7-day",
      variant_id: variant.id,
      item_id: item.id,
      quantity,
      note: "Demo buyer intent payload"
    }
  };
}

async function api(url, method = "GET", body) {
  const options = { method, headers: {} };
  if (body) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  const response = await fetch(url, options);
  const payload = await response.json();
  if (!response.ok) {
    showResponse(payload);
    throw new Error(payload.error || "Request failed");
  }
  showResponse(payload);
  return payload;
}

function lineQuantityStep(line) {
  return isCardItem(line.item.id) ? 50 : 1;
}

function renderCatalog() {
  elements.catalogGrid.innerHTML = "";
  state.products.forEach((product) => {
    const papers = [...new Set(product.variants.map((variant) => variant.supplier_print_description.print_product.paper))];
    const isCards = product.id === "prod-business-cards";
    const initialVariant = product.variants[0];
    const initialItem = initialVariant.items[0];
    const priceText = isCards ? "Quantity tiers, increment 50" : "Choose paper and finish";

    const card = document.createElement("article");
    card.className = "card";
    card.innerHTML = `
      <h3>${product.name}</h3>
      <p class="muted">${product.description}</p>
      <div class="muted">${priceText}</div>
      <span class="badge">${product.supplier_print_description.schema.split("/").slice(-2).join("/")}</span>
      <div class="card-controls">
        <label>Paper
          <select class="paper-select">${papers.map((paper) => `<option>${paper}</option>`).join("")}</select>
        </label>
        <label>Embossing
          <select class="emboss-select">
            <option value="false">No</option>
            <option value="true">Yes</option>
          </select>
        </label>
        <input class="qty-input" type="number" min="${isCards ? 50 : 1}" step="${isCards ? 50 : 1}" value="${isCards ? 50 : 1}" />
        <button class="btn primary">Add to cart</button>
      </div>
    `;
    const updateVariant = () => {
      const paper = card.querySelector(".paper-select").value;
      const embossing = card.querySelector(".emboss-select").value === "true";
      return product.variants.find((variant) => {
        const print = variant.supplier_print_description.print_product;
        return print.paper === paper && print.embossing === embossing;
      }) || initialVariant;
    };
    card.querySelector("button").addEventListener("click", () => {
      const variant = updateVariant();
      const item = variant.items[0];
      const quantityInput = card.querySelector(".qty-input");
      const requested = Number(quantityInput.value) || (isCards ? 50 : 1);
      const quantity = isCards ? Math.max(50, Math.round(requested / 50) * 50) : Math.max(1, requested);
      quantityInput.value = String(quantity);
      addToCart(product, variant, item, quantity);
    });
    elements.catalogGrid.appendChild(card);
  });
}

function renderCart(cartResponse) {
  elements.cartItems.innerHTML = "";
  if (!state.cartLines.length) {
    elements.cartItems.innerHTML = `<p class="muted">Cart is empty.</p>`;
  }

  state.cartLines.forEach((line) => {
    const step = lineQuantityStep(line);
    const print = line.item.buyer_print_description.print_product;
    const responseLine = cartResponse && cartResponse.line_items.find((priced) => priced.id === line.id);
    const supplier = responseLine && responseLine.item;
    const supplierPrint = supplier && supplier.supplier_print_description;
    const uploadCount = supplierPrint ? supplierPrint.print_upload.length : 0;
    const expressFee = print.product_id === "prod-business-cards" ? "$30" : "$35";
    const wrapper = document.createElement("div");
    wrapper.className = "cart-item";
    wrapper.innerHTML = `
      <div class="row"><strong>${line.item.name}</strong><span>${line.quantity}</span></div>
      <div class="row muted">
        <span>${line.item.buyer_print_description.schema}</span>
        <span>${line.item.buyer_print_description.print_upload.length} buyer upload(s)</span>
      </div>
      <div class="variant-summary">Paper: ${print.paper} · Embossing: ${print.embossing ? "Yes" : "No"}</div>
      ${supplierPrint ? `<div class="muted">Supplier presigned uploads: ${uploadCount}</div>` : ""}
      <label class="production-control">Production
        <select class="production-select">
          <option value="opt-production-1-day" ${print.production_option_id === "opt-production-1-day" ? "selected" : ""}>1 day — ${expressFee}</option>
          <option value="opt-production-3-day" ${print.production_option_id === "opt-production-3-day" ? "selected" : ""}>3 day — $15</option>
          <option value="opt-production-7-day" ${print.production_option_id === "opt-production-7-day" ? "selected" : ""}>7 day — $0</option>
        </select>
      </label>
      <div class="qty">
        <button class="btn" data-action="minus">-</button>
        <button class="btn" data-action="plus">+</button>
        <button class="btn danger" data-action="remove">Remove</button>
      </div>
    `;
    wrapper.querySelector('[data-action="minus"]').addEventListener("click", () => updateLineQty(line.id, line.quantity - step));
    wrapper.querySelector('[data-action="plus"]').addEventListener("click", () => updateLineQty(line.id, line.quantity + step));
    wrapper.querySelector('[data-action="remove"]').addEventListener("click", () => removeLine(line.id));
    wrapper.querySelector(".production-select").addEventListener("change", (event) => {
      line.item.buyer_print_description.print_product.production_option_id = event.target.value;
      syncCart().catch((error) => alert(error.message));
    });
    elements.cartItems.appendChild(wrapper);
  });

  if (!cartResponse) {
    elements.cartTotals.textContent = "No cart yet.";
    return;
  }

  elements.cartTotals.textContent = `Subtotal: $${cartResponse.totals.subtotal.toFixed(2)} | Total: $${cartResponse.totals.total.toFixed(2)}`;
}

async function syncCart() {
  if (!state.cartLines.length) {
    renderCart(null);
    return null;
  }
  const payload = {
    line_items: state.cartLines.map((line) => ({
      id: line.id,
      quantity: line.quantity,
      item: line.item
    })),
    currency: "USD",
    context: { channel: "web", locale: "en-US" }
  };
  const cartResponse = await api("/api/cart", "POST", payload);
  renderCart(cartResponse);
  return cartResponse;
}

function addToCart(product, variant, item, quantity) {
  const existing = state.cartLines.find((line) => line.item.id === item.id);
  if (existing) {
    existing.quantity += quantity;
    existing.item.buyer_print_description.print_product.quantity = existing.quantity;
  } else {
    state.cartLines.push({
      id: `line-${Math.random().toString(16).slice(2, 8)}`,
      quantity,
      item: {
        id: item.id,
        name: item.name,
        buyer_print_description: buildBuyerPrintDescription(product, variant, item, quantity)
      }
    });
  }
  syncCart().catch((error) => alert(error.message));
}

function updateLineQty(lineId, quantity) {
  const index = state.cartLines.findIndex((line) => line.id === lineId);
  if (index < 0) return;
  const line = state.cartLines[index];
  const step = lineQuantityStep(line);
  if (quantity <= 0) {
    state.cartLines.splice(index, 1);
  } else {
    const adjusted = isCardItem(line.item.id) ? Math.max(50, Math.round(quantity / 50) * 50) : Math.max(1, quantity);
    line.quantity = adjusted;
    line.item.buyer_print_description.print_product.quantity = adjusted;
  }
  syncCart().catch((error) => alert(error.message));
}

function removeLine(lineId) {
  state.cartLines = state.cartLines.filter((line) => line.id !== lineId);
  syncCart().catch((error) => alert(error.message));
}

async function loadCatalog(query = "") {
  const response = await api(`/api/catalog/search?query=${encodeURIComponent(query)}`);
  state.products = response.products || [];
  renderCatalog();
}

async function createCheckout() {
  if (!state.cartLines.length) {
    alert("Add at least one product first.");
    return;
  }
  const payload = {
    line_items: state.cartLines.map((line) => ({
      id: line.id,
      quantity: line.quantity,
      item: line.item
    })),
    currency: "USD",
    context: { channel: "web", locale: "en-US" },
    buyer: { email: "buyer@example.com" }
  };
  state.checkout = await api("/api/checkout", "POST", payload);
  const summaries = state.checkout.line_items.map((line) => {
    const print = line.item.supplier_print_description.print_product;
    const uploads = line.item.supplier_print_description.print_upload || [];
    return `${line.item.name}: ${print.paper}, embossing ${print.embossing ? "Yes" : "No"}, ${print.production_option_id}, ${uploads.length} presigned upload(s)`;
  });
  elements.checkoutSummary.innerHTML = `<strong>Checkout</strong><br>${summaries.join("<br>")}`;
}

async function completeCheckout() {
  if (!state.checkout) {
    alert("Create checkout first.");
    return;
  }
  state.order = await api("/api/checkout/complete", "POST", state.checkout);
}

async function directRejectDemo() {
  state.order = await api("/api/order/reject-demo", "POST", {});
}

async function belatedCancelDemo() {
  state.order = await api("/api/order/belated-cancel-demo", "POST", {});
}

elements.searchInput.addEventListener("input", (event) => {
  loadCatalog(event.target.value).catch((error) => alert(error.message));
});
elements.checkoutBtn.addEventListener("click", () => createCheckout().catch((error) => alert(error.message)));
elements.completeBtn.addEventListener("click", () => completeCheckout().catch((error) => alert(error.message)));
elements.rejectBtn.addEventListener("click", () => directRejectDemo().catch((error) => alert(error.message)));
elements.belatedBtn.addEventListener("click", () => belatedCancelDemo().catch((error) => alert(error.message)));

loadCatalog().catch((error) => {
  elements.catalogGrid.innerHTML = `<p class="muted">Failed to load catalog: ${error.message}</p>`;
});
