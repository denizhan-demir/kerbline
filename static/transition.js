// Series switch: coloured strips slide in from the left when you pick another series,
// the new page opens behind them, and the strips slide away to the right.
//
// How the two pages talk: this page saves {to, at} in sessionStorage and then follows the link.
// A small script in the <head> of base.html reads it on the new page and adds "curtain-in"
// to <html> before anything is drawn, so the new page starts covered.

(function () {
    const root = document.documentElement;
    const curtain = document.querySelector(".curtain");
    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
    const STORAGE_KEY = "kerbline-curtain";

    if (!curtain) {
        return;
    }

    let giveUpTimer = null;

    // Resolves when every strip (and the name) has finished moving.
    // The timer is a safety net for browsers that report no animations.
    function animationsDone(fallbackMs) {
        const waitForAnimations = Promise.all(
            curtain.getAnimations({ subtree: true })
                .filter(function (animation) {
                    return animation.effect && animation.effect.getTiming().iterations !== Infinity;
                })
                .map(function (animation) {
                    return animation.finished.catch(function () {});
                })
        );
        const timer = new Promise(function (resolve) {
            setTimeout(resolve, fallbackMs);
        });
        return Promise.race([waitForAnimations, timer]);
    }

    // Chrome and Edge can start loading the next page while the strips are still moving,
    // and then use that copy when the browser really goes there. Other browsers just load it then.
    function prefetch(url) {
        if (!HTMLScriptElement.supports || !HTMLScriptElement.supports("speculationrules")) {
            return;
        }
        const rules = document.createElement("script");
        rules.type = "speculationrules";
        rules.className = "curtain-prefetch";
        rules.textContent = JSON.stringify({ prefetch: [{ source: "list", urls: [url] }] });
        document.head.appendChild(rules);
    }

    // The strips slide away to the right and the page behind them shows.
    function reveal() {
        clearTimeout(giveUpTimer);
        for (const rules of document.querySelectorAll(".curtain-prefetch")) {
            rules.remove();
        }
        if (!root.classList.contains("curtain-in") && !root.classList.contains("curtain-cover")) {
            return;
        }
        root.classList.remove("curtain-in", "curtain-cover");
        // Restart the animations even if "curtain-out" was used before (back button).
        root.classList.remove("curtain-out");
        void curtain.offsetWidth;
        root.classList.add("curtain-out");
        animationsDone(1600).then(function () {
            root.classList.remove("curtain-out");
        });
    }

    // The strips slide in, then the browser goes to the new series.
    function cover(link) {
        const name = link.querySelector(".series-name");
        curtain.dataset.series = link.dataset.series;
        curtain.querySelector(".curtain-label b").textContent = (name || link).textContent.trim();

        root.classList.remove("curtain-in", "curtain-out");
        void curtain.offsetWidth;
        root.classList.add("curtain-cover");
        prefetch(link.href);

        try {
            sessionStorage.setItem(STORAGE_KEY, JSON.stringify({ to: link.dataset.series, at: Date.now() }));
        } catch (error) {
            // Without storage the new page simply opens without the strips.
        }

        animationsDone(900).then(function () {
            window.location.href = link.href;
            // If the new page never comes (stopped, offline), don't leave the screen covered.
            // Same 12 seconds as in base.html: a page that comes later just opens normally.
            giveUpTimer = setTimeout(reveal, 12000);
        });
    }

    document.addEventListener("click", function (event) {
        const link = event.target.closest(".series-nav a[data-series]");
        if (!link || event.defaultPrevented) {
            return;
        }
        // New tab, new window and so on: let the browser do its normal thing.
        if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) {
            return;
        }
        if (reduceMotion.matches || link.dataset.series === root.dataset.series) {
            return;
        }
        event.preventDefault();
        if (!root.classList.contains("curtain-cover")) {
            cover(link);
        }
    });

    // The old page is about to be replaced: skip the normal fade, the strips already cover it.
    window.addEventListener("pageswap", function (event) {
        if (event.viewTransition && root.classList.contains("curtain-cover")) {
            event.viewTransition.skipTransition();
        }
    });

    // Back button: the browser can bring this page back exactly as it was left, covered.
    window.addEventListener("pageshow", function (event) {
        if (event.persisted && root.classList.contains("curtain-cover")) {
            reveal();
        }
    });

    // This page was opened by the curtain: let the browser draw it once, then slide the strips away.
    // No need to wait: the first frame of the animation is the covered screen itself.
    if (root.classList.contains("curtain-in")) {
        reveal();
    }
})();
