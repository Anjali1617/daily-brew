/* ==========================================================================
   Reusable JSON-driven Product Details Template Controller
   ========================================================================== */

document.addEventListener("DOMContentLoaded", async () => {
  const root = document.getElementById("productTemplateRoot");
  const switcher = document.getElementById("productSwitcher");
  const { escapeHtml, formatINR, fetchProducts } = window.DailyBrew;

  const params = new URLSearchParams(window.location.search);
  let requestedId = params.get("id");

  let allProducts = [];
  try {
    allProducts = await fetchProducts();
  } catch {
    root.innerHTML = `
      <div class="empty-state" style="margin-top:2rem;">
        <h2>Unable to load product catalog</h2>
        <p>Please check your connection or return to the <a href="/products" class="text-action">Products page</a>.</p>
      </div>`;
    return;
  }

  if (!allProducts.length) {
    root.innerHTML = `<div class="empty-state" style="margin-top:2rem;">No products available.</div>`;
    return;
  }

  if (!requestedId) {
    requestedId = allProducts[0].id;
  }

  function renderSwitcher(activeId) {
    if (!switcher) return;
    switcher.innerHTML =
      `<span class="eyebrow" style="margin-right:0.5rem;">Select Edition:</span>` +
      allProducts
        .map(
          (p) =>
            `<button type="button" class="switcher-pill ${p.id === activeId ? "is-active" : ""}" data-switch-id="${escapeHtml(p.id)}">${escapeHtml(p.name)}</button>`
        )
        .join("");

    switcher.querySelectorAll("[data-switch-id]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const nextId = btn.getAttribute("data-switch-id");
        const nextUrl = `/product?id=${encodeURIComponent(nextId)}`;
        window.history.pushState({ id: nextId }, "", nextUrl);
        loadAndRenderProduct(nextId);
      });
    });
  }

  async function loadAndRenderProduct(productId) {
    renderSwitcher(productId);
    try {
      const resp = await fetch(`/api/products/${encodeURIComponent(productId)}`);
      if (!resp.ok) {
        root.innerHTML = `
          <div class="empty-state" style="margin-top:2rem;">
            <h2>Product Not Found</h2>
            <p>We could not find a product matching &ldquo;${escapeHtml(productId)}&rdquo;.</p>
            <a href="/products" class="btn btn--primary" style="margin-top:1rem;">View All Products</a>
          </div>`;
        return;
      }
      const data = await resp.json();
      renderProduct(data.product);
    } catch {
      root.innerHTML = `<div class="empty-state" style="margin-top:2rem;">Failed to load product details.</div>`;
    }
  }

  function renderProduct(p) {
    document.title = `${p.name} — DAILY BREW`;
    const images = Array.isArray(p.images) && p.images.length ? p.images : ["/static/images/classic-cold-brew.png"];
    const discount = Number(p.discount_percent || 0);
    const hasMrp = typeof p.mrp === "number" && p.mrp > p.price;

    const benefitsHtml = (p.benefits || [])
      .map(
        (b, idx) => `
        <article class="benefit-item">
          <span class="benefit-item__num">0${idx + 1} / BENEFIT</span>
          <h3 class="benefit-item__title">${escapeHtml(b.title)}</h3>
          <p class="benefit-item__text">${escapeHtml(b.detail)}</p>
        </article>`
      )
      .join("");

    const ingredientsHtml = (p.ingredients || [])
      .map((item) => `<li>${escapeHtml(item)}</li>`)
      .join("");

    const serveHtml = (p.how_to_serve || [])
      .map((step, idx) => `<li><strong style="font-family:var(--font-mono); color:var(--accent-burnt); margin-right:0.5rem;">0${idx + 1}</strong>${escapeHtml(step)}</li>`)
      .join("");

    const faqsHtml = (p.faqs || [])
      .map(
        (faq, idx) => `
        <details class="faq-item" ${idx === 0 ? "open" : ""}>
          <summary>${escapeHtml(faq.question)}</summary>
          <p>${escapeHtml(faq.answer)}</p>
        </details>`
      )
      .join("");

    const reviewsHtml = (p.reviews || [])
      .map(
        (rev) => `
        <article class="quote-card">
          <div>
            <div style="font-family:var(--font-mono); font-size:0.74rem; color:var(--accent-burnt); margin-bottom:0.4rem;">
              ${"★".repeat(Number(rev.rating || 5))}${"☆".repeat(Math.max(0, 5 - Number(rev.rating || 5)))} &middot; ${escapeHtml(rev.title || "")}
            </div>
            <p class="quote-card__text" style="font-size:1rem;">&ldquo;${escapeHtml(rev.comment)}&rdquo;</p>
          </div>
          <div class="quote-card__meta">${escapeHtml(rev.author)} &middot; ${escapeHtml(rev.location || "India")}</div>
        </article>`
      )
      .join("");

    const thumbsHtml = images
      .map(
        (src, idx) => `
        <button type="button" class="pdp-thumb ${idx === 0 ? "is-active" : ""}" data-thumb-src="${escapeHtml(src)}" aria-label="View product image ${idx + 1}">
          <img src="${escapeHtml(src)}" alt="${escapeHtml(p.name)} thumbnail ${idx + 1}" />
        </button>`
      )
      .join("");

    root.innerHTML = `
      <section class="pdp-hero">
        <div>
          <div class="pdp-gallery__main">
            <img id="pdpMainImage" src="${escapeHtml(images[0])}" alt="${escapeHtml(p.name)}" />
          </div>
          <div class="pdp-gallery__thumbs">${thumbsHtml}</div>
        </div>

        <div>
          <span class="eyebrow"><span class="eyebrow__num">EDITION</span> ${escapeHtml(p.roast_profile || p.badge || "Cold Brew")}</span>
          <h1 class="pdp-title">${escapeHtml(p.name)}</h1>
          <p class="pdp-subtitle">${escapeHtml(p.subtitle || p.pack_size || "")}</p>

          <div class="pdp-price-row">
            <span class="price-block__selling">${formatINR(p.price)}</span>
            ${hasMrp ? `<span class="price-block__mrp">MRP ${formatINR(p.mrp)}</span>` : ""}
            ${discount > 0 ? `<span class="pdp-discount-tag">${discount}% OFF</span>` : ""}
          </div>

          <p style="margin:0; color:var(--ink-charcoal);">${escapeHtml(p.description)}</p>

          <div class="pdp-specs">
            <div class="pdp-spec-box">
              <span class="pdp-spec-box__label">Pack Format</span>
              <span class="pdp-spec-box__val">${escapeHtml(p.pack_size || "200 ml × 6 pack")}</span>
            </div>
            <div class="pdp-spec-box">
              <span class="pdp-spec-box__label">Caffeine / Bottle</span>
              <span class="pdp-spec-box__val">~${escapeHtml(p.caffeine_mg || 150)} mg</span>
            </div>
          </div>

          <div style="display:flex; flex-wrap:wrap; gap:0.85rem;">
            <a href="/brew-buddy?q=${encodeURIComponent("Tell me about " + p.name)}" class="btn btn--primary">Ask Brew Buddy About This</a>
            <a href="/products" class="btn btn--outline">All Editions</a>
          </div>
        </div>
      </section>

      <section class="section">
        <span class="eyebrow"><span class="eyebrow__num">01</span> Three Key Benefits</span>
        <h2 class="section-heading" style="margin-bottom:1.75rem;">Crafted for smooth daily focus.</h2>
        <div class="benefits-grid">${benefitsHtml}</div>
      </section>

      <section class="pdp-details-grid" style="border-bottom:1px solid var(--rule-hairline);">
        <div>
          <span class="eyebrow"><span class="eyebrow__num">02</span> Ingredients &amp; Nutrition</span>
          <h2 class="section-heading">What&rsquo;s inside every bottle.</h2>
          <ul class="editorial-list">${ingredientsHtml}</ul>
          <p style="margin-top:1rem; font-family:var(--font-mono); font-size:0.8rem; color:var(--ink-muted);">${escapeHtml(p.nutrition_notes || "")}</p>
        </div>

        <div>
          <span class="eyebrow"><span class="eyebrow__num">03</span> Serving Ritual</span>
          <h2 class="section-heading">How to serve.</h2>
          <ol class="editorial-list">${serveHtml}</ol>
        </div>
      </section>

      <section class="section">
        <span class="eyebrow"><span class="eyebrow__num">04</span> Frequently Asked Questions</span>
        <h2 class="section-heading" style="margin-bottom:1.5rem;">Good to know before you pour.</h2>
        <div>${faqsHtml}</div>
      </section>

      <section class="section" style="border-bottom:none;">
        <span class="eyebrow"><span class="eyebrow__num">05</span> Verified Customer Reviews</span>
        <h2 class="section-heading" style="margin-bottom:1.5rem;">Tasting notes from customers.</h2>
        <div class="testimonials-grid">${reviewsHtml}</div>
      </section>
    `;

    const mainImg = document.getElementById("pdpMainImage");
    root.querySelectorAll("[data-thumb-src]").forEach((thumb) => {
      thumb.addEventListener("click", () => {
        const src = thumb.getAttribute("data-thumb-src");
        if (mainImg && src) mainImg.src = src;
        root.querySelectorAll(".pdp-thumb").forEach((t) => t.classList.remove("is-active"));
        thumb.classList.add("is-active");
      });
    });
  }

  window.addEventListener("popstate", () => {
    const p = new URLSearchParams(window.location.search).get("id") || allProducts[0].id;
    loadAndRenderProduct(p);
  });

  loadAndRenderProduct(requestedId);
});
