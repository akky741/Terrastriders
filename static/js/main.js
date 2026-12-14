(function () {
  "use strict";
  window.filterCards = function () {
    const field = document.getElementById("stateSearch");
    const query = (field?.value || "").trim().toLowerCase();
    document.querySelectorAll(".destination-item").forEach((card) => {
      card.hidden = !((card.dataset.search || "").toLowerCase().includes(query));
    });
  };

  document.addEventListener("DOMContentLoaded", () => {
    // Navigation menus are click/tap controlled by Bootstrap; no pointer-hover opening.

    // Page backgrounds are selected and uploaded by an administrator.

    // Reveal content as it enters the viewport. Reduced-motion users see all content immediately.
    const reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const revealTargets = document.querySelectorAll(
      ".admin-box, .admin-stats > div, .admin-menu > a, .trip-card, .adventure-card, .review-card, .award-card, .destination-card, .booking-aside, .contact-card, .form-card, .testimonial-card, .feature-card, .plan-box, .admin-list-row"
    );
    revealTargets.forEach((el, index) => {
      el.setAttribute("data-reveal", "");
      if (index % 4) el.setAttribute("data-reveal-delay", String(index % 4));
    });

    if (reduceMotion || !("IntersectionObserver" in window)) {
      document.querySelectorAll("[data-reveal]").forEach((el) => el.classList.add("is-visible"));
      document.querySelectorAll("[data-draw-line]").forEach((el) => el.classList.add("is-drawn"));
    } else {
      const revealObserver = new IntersectionObserver((entries, observer) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add("is-visible");
            observer.unobserve(entry.target);
          }
        });
      }, { threshold: 0.12, rootMargin: "0px 0px -35px 0px" });
      document.querySelectorAll("[data-reveal]").forEach((el) => revealObserver.observe(el));

      const lineObserver = new IntersectionObserver((entries, observer) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            const path = entry.target;
            try {
              const length = path.getTotalLength();
              path.style.setProperty("--line-length", String(length));
              path.style.strokeDasharray = String(length);
              path.style.strokeDashoffset = String(length);
              requestAnimationFrame(() => path.classList.add("is-drawn"));
            } catch (_) { path.classList.add("is-drawn"); }
            observer.unobserve(path);
          }
        });
      }, { threshold: 0.2 });
      document.querySelectorAll("[data-draw-line]").forEach((path) => lineObserver.observe(path));
    }

    // Buttons and links with a northeast arrow get the same diagonal arrow micro-interaction.
    document.querySelectorAll(".btn, .enquiry-nav-button, .terra-call-button").forEach((control) => {
      if (!control.querySelector("[aria-hidden=\"true\"]") && /→|→/.test(control.textContent || "")) {
        const arrow = Array.from(control.childNodes).find((node) => node.nodeType === Node.TEXT_NODE && /→|→/.test(node.textContent || ""));
        if (arrow) {
          const span = document.createElement("span");
          span.setAttribute("aria-hidden", "true");
          span.textContent = arrow.textContent.trim().slice(-1);
          arrow.textContent = arrow.textContent.replace(/[→→]/g, "");
          control.appendChild(span);
        }
      }
    });
  });
})();
