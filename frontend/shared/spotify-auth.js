(function () {
  const API_BASE_URL = window.RECOLLECT_API_BASE_URL || "http://127.0.0.1:8000";
  const AUTH_MESSAGE_TYPE = "recollect.spotify.connected";
  const POPUP_FEATURES = "popup,width=520,height=720,menubar=no,toolbar=no,location=yes,status=no";

  let currentStatus = null;
  let initialized = false;

  function widgets() {
    return Array.from(document.querySelectorAll(".spotify-widget"));
  }

  function resolveApiUrl(path) {
    if (!path) return `${API_BASE_URL}/spotify/login`;
    if (/^https?:\/\//i.test(path)) return path;
    return `${API_BASE_URL}${path}`;
  }

  function displayProduct(product) {
    if (!product) return "Spotify account";
    return `Spotify ${product.charAt(0).toUpperCase()}${product.slice(1)}`;
  }

  function setWidget(widget, state, topText, bottomText, imageUrl) {
    const top = widget.querySelector(".text-top");
    const bottom = widget.querySelector(".text-bottom");
    const avatar = widget.querySelector(".spotify-avatar");

    widget.dataset.spotifyState = state;
    widget.setAttribute("role", "button");
    widget.tabIndex = 0;

    if (top) top.textContent = topText;
    if (bottom) bottom.textContent = bottomText;

    if (avatar) {
      if (imageUrl) {
        avatar.style.backgroundImage = `url(${imageUrl})`;
        avatar.style.backgroundSize = "cover";
        widget.classList.add("has-profile-image");
      } else {
        avatar.style.backgroundImage = "";
        avatar.style.backgroundSize = "";
        widget.classList.remove("has-profile-image");
      }
    }

    widget.title = bottomText ? `${topText} ${bottomText}` : topText;
  }

  function setAll(state, topText, bottomText, imageUrl) {
    widgets().forEach((widget) => setWidget(widget, state, topText, bottomText, imageUrl));
  }

  function applyStatus(status) {
    currentStatus = status;

    if (!status.configured) {
      setAll("not-configured", "Spotify unavailable", "Backend setup needed");
      return;
    }

    if (status.needsReconnect) {
      setAll("needs-reconnect", "Spotify permissions", "Reconnect account");
      return;
    }

    if (status.authorized) {
      const profile = status.profile || {};
      const name = profile.displayName || "Spotify account";
      const product = displayProduct(profile.product);
      setAll("authorized", "Connected as", name, profile.imageUrl);
      widgets().forEach((widget) => {
        widget.title = `${product}: ${name}`;
      });
      return;
    }

    setAll("unauthorized", "Spotify", "Connect account");
  }

  async function refresh() {
    if (!currentStatus) {
      setAll("loading", "Spotify", "Checking connection...");
    }

    try {
      const response = await fetch(`${API_BASE_URL}/spotify/status`, { cache: "no-store" });
      if (!response.ok) throw new Error(`Spotify status failed with ${response.status}`);
      const status = await response.json();
      applyStatus(status);
      return status;
    } catch (error) {
      currentStatus = null;
      setAll("offline", "Spotify", "Backend offline");
      return null;
    }
  }

  function login(path) {
    const url = resolveApiUrl(path || (currentStatus && currentStatus.loginUrl));
    setAll("connecting", "Spotify", "Opening login...");

    const popup = window.open(url, "recollect_spotify_login", POPUP_FEATURES);
    if (!popup || popup.closed || typeof popup.closed === "undefined") {
      window.location.href = url;
      return;
    }

    const watcher = window.setInterval(() => {
      if (popup.closed) {
        window.clearInterval(watcher);
        refresh();
      }
    }, 700);
  }

  function handleWidgetClick() {
    if (currentStatus && !currentStatus.configured) {
      window.alert("Spotify API keys are missing in backend/.env.");
      return;
    }

    if (currentStatus && currentStatus.authorized) {
      if (window.confirm("Reconnect Spotify with a different account?")) {
        login("/spotify/reconnect");
      }
      return;
    }

    login(currentStatus && currentStatus.loginUrl);
  }

  function bindWidgets() {
    widgets().forEach((widget) => {
      if (widget.dataset.spotifyAuthBound === "true") return;
      widget.dataset.spotifyAuthBound = "true";
      widget.addEventListener("click", handleWidgetClick);
      widget.addEventListener("keydown", (event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          handleWidgetClick();
        }
      });
    });
  }

  function init() {
    if (initialized) return;
    initialized = true;
    bindWidgets();
    refresh();
  }

  window.addEventListener("message", (event) => {
    if (event.data && event.data.type === AUTH_MESSAGE_TYPE) {
      refresh();
    }
  });

  window.addEventListener("focus", () => {
    if (currentStatus && currentStatus.authorized) return;
    refresh();
  });

  window.RecollectSpotify = {
    refresh,
    login,
    isAuthorized: () => Boolean(currentStatus && currentStatus.authorized),
    status: () => currentStatus,
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
