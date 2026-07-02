(function () {
  let modal;
  let toastTimer;

  function injectStyles() {
    if (document.getElementById("recollect-placeholder-styles")) return;

    const style = document.createElement("style");
    style.id = "recollect-placeholder-styles";
    style.textContent = `
      .recollect-modal-overlay {
        position: fixed;
        inset: 0;
        z-index: 2000;
        display: none;
        align-items: center;
        justify-content: center;
        padding: 24px;
        background: rgba(0, 0, 0, 0.62);
        backdrop-filter: blur(8px);
      }

      .recollect-modal-overlay.is-open {
        display: flex;
      }

      .recollect-modal {
        width: min(560px, 100%);
        max-height: min(680px, 86vh);
        overflow: hidden;
        display: flex;
        flex-direction: column;
        background: rgba(17, 28, 54, 0.98);
        border: 1px solid rgba(255, 255, 255, 0.16);
        border-radius: 12px;
        box-shadow: 0 24px 80px rgba(0, 0, 0, 0.45);
      }

      .recollect-modal-header {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 16px;
        padding: 18px 20px;
        border-bottom: 1px solid rgba(255, 255, 255, 0.12);
      }

      .recollect-modal-title {
        color: rgba(218, 217, 219, 1);
        font-size: 20px;
        font-weight: 600;
        margin: 0;
      }

      .recollect-modal-close {
        width: 34px;
        height: 34px;
        border: 1px solid rgba(255, 255, 255, 0.16);
        border-radius: 50%;
        background: rgba(9, 17, 32, 0.75);
        color: rgba(218, 217, 219, 1);
        cursor: pointer;
        font-size: 20px;
        line-height: 1;
      }

      .recollect-modal-body {
        overflow-y: auto;
        padding: 20px;
      }

      .recollect-search-input {
        width: 100%;
        height: 44px;
        padding: 0 14px;
        border: 1px solid rgba(255, 255, 255, 0.16);
        border-radius: 8px;
        outline: none;
        background: rgba(9, 17, 32, 0.85);
        color: rgba(218, 217, 219, 1);
        font: inherit;
      }

      .recollect-result-list {
        display: flex;
        flex-direction: column;
        gap: 10px;
        margin-top: 16px;
      }

      .recollect-result-item {
        width: 100%;
        text-align: left;
        border: 1px solid rgba(255, 255, 255, 0.1);
        border-radius: 8px;
        padding: 12px;
        cursor: pointer;
        background: rgba(25, 36, 66, 0.8);
        color: rgba(218, 217, 219, 1);
      }

      .recollect-result-item:hover,
      .recollect-result-item:focus-visible {
        border-color: rgba(121, 163, 245, 0.75);
      }

      .recollect-result-title {
        display: block;
        font-size: 15px;
        font-weight: 600;
        overflow-wrap: anywhere;
      }

      .recollect-result-meta,
      .recollect-empty-text,
      .recollect-profile-line {
        color: rgba(137, 143, 171, 1);
        font-size: 14px;
        line-height: 1.5;
      }

      .recollect-profile-card {
        display: flex;
        align-items: center;
        gap: 14px;
      }

      .recollect-profile-avatar {
        width: 52px;
        height: 52px;
        border-radius: 50%;
        display: grid;
        place-items: center;
        flex-shrink: 0;
        background: rgba(121, 163, 245, 0.18);
        border: 1px solid rgba(121, 163, 245, 0.42);
        color: rgba(218, 217, 219, 1);
        font-weight: 700;
      }

      .recollect-toast {
        position: fixed;
        right: 24px;
        bottom: 24px;
        z-index: 2100;
        max-width: min(340px, calc(100vw - 48px));
        padding: 12px 14px;
        border-radius: 8px;
        background: rgba(17, 28, 54, 0.98);
        border: 1px solid rgba(255, 255, 255, 0.16);
        color: rgba(218, 217, 219, 1);
        box-shadow: 0 16px 40px rgba(0, 0, 0, 0.35);
      }
    `;
    document.head.appendChild(style);
  }

  function ensureModal() {
    if (modal) return modal;

    injectStyles();
    modal = document.createElement("div");
    modal.className = "recollect-modal-overlay";
    modal.innerHTML = `
      <div class="recollect-modal" role="dialog" aria-modal="true">
        <div class="recollect-modal-header">
          <h2 class="recollect-modal-title"></h2>
          <button class="recollect-modal-close" type="button" aria-label="Close">x</button>
        </div>
        <div class="recollect-modal-body"></div>
      </div>
    `;

    modal.addEventListener("click", (event) => {
      if (event.target === modal) closeModal();
    });
    modal.querySelector(".recollect-modal-close").addEventListener("click", closeModal);
    document.body.appendChild(modal);
    return modal;
  }

  function closeModal() {
    if (modal) modal.classList.remove("is-open");
  }

  function openModal(title, body) {
    const activeModal = ensureModal();
    activeModal.querySelector(".recollect-modal-title").textContent = title;
    activeModal.querySelector(".recollect-modal-body").innerHTML = body;
    activeModal.classList.add("is-open");
    activeModal.querySelector(".recollect-modal-close").focus();
  }

  function escapeHtml(value) {
    return String(value || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function showToast(message) {
    injectStyles();
    let toast = document.querySelector(".recollect-toast");
    if (!toast) {
      toast = document.createElement("div");
      toast.className = "recollect-toast";
      document.body.appendChild(toast);
    }

    toast.textContent = message;
    window.clearTimeout(toastTimer);
    toastTimer = window.setTimeout(() => {
      toast.remove();
    }, 2400);
  }

  function getEntries() {
    try {
      return JSON.parse(localStorage.getItem("recollect_entries")) || [];
    } catch (error) {
      return [];
    }
  }

  function renderSearchResults(container, query) {
    const normalizedQuery = query.trim().toLowerCase();
    const entries = getEntries();
    const matches = normalizedQuery
      ? entries.filter((entry) => {
          const searchable = [
            entry.title,
            entry.text,
            entry.mood,
            entry.date,
            entry.time,
          ].join(" ").toLowerCase();
          return searchable.includes(normalizedQuery);
        })
      : entries.slice(0, 6);

    if (!matches.length) {
      container.innerHTML = `<p class="recollect-empty-text">No matching journals.</p>`;
      return;
    }

    container.innerHTML = matches.slice(0, 8).map((entry) => {
      const title = escapeHtml(entry.title || "Untitled Entry");
      const date = escapeHtml(entry.date || "");
      const time = escapeHtml(entry.time || "");
      const mood = escapeHtml(entry.mood || "Untagged");
      const id = escapeHtml(entry.id);
      return `
        <button class="recollect-result-item" type="button" data-entry-id="${id}">
          <span class="recollect-result-title">${title}</span>
          <span class="recollect-result-meta">${date} ${time} - ${mood}</span>
        </button>
      `;
    }).join("");
  }

  function openSearch() {
    openModal(
      "Search Journals",
      `
        <input class="recollect-search-input" type="search" placeholder="Search title, text, mood, or date" autocomplete="off" />
        <div class="recollect-result-list"></div>
      `
    );

    const input = modal.querySelector(".recollect-search-input");
    const results = modal.querySelector(".recollect-result-list");
    renderSearchResults(results, "");
    input.focus();

    input.addEventListener("input", () => renderSearchResults(results, input.value));
    results.addEventListener("click", (event) => {
      const item = event.target.closest(".recollect-result-item");
      if (!item) return;
      window.location.href = `../Journal/index.html?id=${encodeURIComponent(item.dataset.entryId)}`;
    });
  }

  function openNotifications() {
    openModal(
      "Notifications",
      `<p class="recollect-empty-text">No notifications yet.</p>`
    );
    showToast("No notifications yet.");
  }

  function openProfile() {
    openModal(
      "Profile",
      `
        <div class="recollect-profile-card">
          <div class="recollect-profile-avatar">RC</div>
          <div>
            <div class="recollect-result-title">Re:collect User</div>
            <div class="recollect-profile-line">Local journal profile</div>
          </div>
        </div>
      `
    );
  }

  function bindButton(selector, handler, label) {
    document.querySelectorAll(selector).forEach((button) => {
      if (button.dataset.placeholderBound === "true") return;
      button.dataset.placeholderBound = "true";
      button.setAttribute("role", "button");
      button.tabIndex = 0;
      if (label) button.title = label;
      if (label) button.setAttribute("aria-label", label);
      button.addEventListener("click", handler);
      button.addEventListener("keydown", (event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          handler();
        }
      });
    });
  }

  function init() {
    injectStyles();
    bindButton(".btn-search", openSearch, "Search journals");
    bindButton(".btn-bell", openNotifications, "Notifications");
    bindButton(".profile-pic", openProfile, "Profile");
  }

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") closeModal();
  });

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
