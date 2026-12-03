/* ==========================================================================
   DAILY BREW — Shared Frontend Helpers (Navigation, Offers, Product Cards)
   ========================================================================== */

window.DailyBrew = (() => {
  function escapeHtml(value) {
    return String(value ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function formatINR(amount) {
    if (typeof amount !== "number" || Number.isNaN(amount)) return "—";
    return `₹${amount.toLocaleString("en-IN")}`;
  }

  function initNavigation() {
    const toggle = document.getElementById("navToggle");
    const links = document.getElementById("navLinks");
    if (!toggle || !links) return;

    toggle.addEventListener("click", () => {
      const expanded = toggle.getAttribute("aria-expanded") === "true";
      toggle.setAttribute("aria-expanded", String(!expanded));
      links.classList.toggle("is-open", !expanded);
    });
  }

  async function loadPromotionalBanner() {
    const strip = document.getElementById("promoStrip");
    if (!strip) return;

    try {
      const resp = await fetch("/api/offers");
      if (!resp.ok) return;
      const data = await resp.json();
      const offer = data && data.active_offer;
      if (!offer || !offer.is_visible) {
        strip.hidden = true;
        return;
      }

      const titleEl = strip.querySelector("[data-offer-title]");
      const descEl = strip.querySelector("[data-offer-desc]");
      const codeBtn = strip.querySelector("[data-offer-code]");

      if (titleEl) titleEl.textContent = offer.title || "SPECIAL OFFER";
      if (descEl) descEl.textContent = offer.description || "";
      if (codeBtn) {
        const code = offer.coupon_code || "";
        codeBtn.textContent = code ? `CODE: ${code}` : "";
        codeBtn.hidden = !code;
        codeBtn.onclick = async () => {
          if (!code) return;
          try {
            await navigator.clipboard.writeText(code);
            codeBtn.textContent = `COPIED: ${code}`;
            setTimeout(() => {
              codeBtn.textContent = `CODE: ${code}`;
            }, 1800);
          } catch {
            // Clipboard may be restricted in non-HTTPS test environments.
          }
        };
      }
      strip.hidden = false;
    } catch {
      strip.hidden = true;
    }
  }

  async function fetchProducts() {
    const resp = await fetch("/api/products");
    if (!resp.ok) {
      throw new Error("Unable to load products.");
    }
    const data = await resp.json();
    return Array.isArray(data.products) ? data.products : [];
  }

  function renderProductCard(product) {
    const imgSrc =
      Array.isArray(product.images) && product.images.length > 0
        ? product.images[0]
        : "/static/images/classic-cold-brew.png";
    const discount = Number(product.discount_percent || 0);
    const hasMrp = typeof product.mrp === "number" && product.mrp > product.price;

    return `
      <article class="product-card">
        <a href="/product?id=${encodeURIComponent(product.id)}" class="product-card__media" aria-label="View ${escapeHtml(product.name)}">
          <img class="product-card__img" src="${escapeHtml(imgSrc)}" alt="${escapeHtml(product.name)}" loading="lazy" />
          ${product.badge ? `<span class="product-card__badge">${escapeHtml(product.badge)}</span>` : ""}
          ${discount > 0 ? `<span class="product-card__discount">${discount}% OFF</span>` : ""}
        </a>
        <div class="product-card__body">
          <span class="product-card__pack">${escapeHtml(product.pack_size || "")}</span>
          <h3 class="product-card__title">
            <a href="/product?id=${encodeURIComponent(product.id)}">${escapeHtml(product.name)}</a>
          </h3>
          <p class="product-card__desc">${escapeHtml(product.description || "")}</p>
          <div class="product-card__footer">
            <div class="price-block">
              <span class="price-block__selling">${formatINR(product.price)}</span>
              ${hasMrp ? `<span class="price-block__mrp">${formatINR(product.mrp)}</span>` : ""}
              ${discount > 0 ? `<span class="price-block__save">Save ${discount}%</span>` : ""}
            </div>
            <a class="text-action" href="/product?id=${encodeURIComponent(product.id)}">View Details &rarr;</a>
          </div>
        </div>
      </article>
    `;
  }

  document.addEventListener("DOMContentLoaded", () => {
    initNavigation();
    loadPromotionalBanner();
  });

  return {
    escapeHtml,
    formatINR,
    fetchProducts,
    renderProductCard,
  };
})();
