(function () {
  var nav = document.getElementById("site-nav");
  var toggle = document.querySelector(".nav-toggle");
  var narrow = window.matchMedia("(max-width: 860px)");

  function closeMenu() {
    if (!nav || !toggle) return;
    nav.classList.remove("is-open");
    toggle.setAttribute("aria-expanded", "false");
    toggle.textContent = "Menu";
  }

  if (toggle && nav) {
    toggle.addEventListener("click", function () {
      var open = !nav.classList.contains("is-open");
      nav.classList.toggle("is-open", open);
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
      toggle.textContent = open ? "Close" : "Menu";
    });
    nav.querySelectorAll("a").forEach(function (link) {
      link.addEventListener("click", closeMenu);
    });
  }

  narrow.addEventListener("change", function () {
    if (!narrow.matches) closeMenu();
  });

  var links = nav ? Array.prototype.slice.call(nav.querySelectorAll("a[href^='#']")) : [];
  var byId = {};
  links.forEach(function (link) {
    byId[link.getAttribute("href").slice(1)] = link;
  });

  var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var reveals = document.querySelectorAll(".reveal");
  if (!reduceMotion && "IntersectionObserver" in window) {
    var shown = new IntersectionObserver(
      function (entries) {
        entries.forEach(function (entry) {
          if (!entry.isIntersecting) return;
          entry.target.classList.add("is-in");
          shown.unobserve(entry.target);
        });
      },
      { rootMargin: "0px 0px -48px 0px", threshold: 0 }
    );
    reveals.forEach(function (el) { shown.observe(el); });
  } else {
    reveals.forEach(function (el) { el.classList.add("is-in"); });
  }

  if ("IntersectionObserver" in window) {
    var current = new IntersectionObserver(
      function (entries) {
        entries.forEach(function (entry) {
          var link = byId[entry.target.id];
          if (!link || !entry.isIntersecting) return;
          links.forEach(function (item) {
            item.removeAttribute("aria-current");
          });
          link.setAttribute("aria-current", "true");
        });
      },
      { rootMargin: "-42% 0px -48% 0px", threshold: 0.01 }
    );
    document.querySelectorAll("main section[id]").forEach(function (section) {
      current.observe(section);
    });
  }

  var counts = document.getElementById("download-counts");
  var leader = document.getElementById("download-leader");
  var labels = { windows: "Windows", linux: "Linux", android: "Android" };

  function platformOf(name) {
    var n = String(name || "").toLowerCase();
    if (n.endsWith(".sha256")) return "";
    if (n.endsWith(".apk")) return "android";
    if (n.endsWith(".exe")) return "windows";
    if (n.indexOf("sdk") !== -1 || n.endsWith(".zip")) return "";
    if (n.indexOf("linux") !== -1 || n.endsWith(".tar.xz") || n.endsWith(".tar.gz") || n.indexOf("setup") !== -1) return "linux";
    return "";
  }

  function paintFigure(target) {
    var figure = document.getElementById("download-total");
    if (!figure) return;
    figure.setAttribute("aria-label", target + " global downloads");
    if (reduceMotion || target < 1) {
      figure.textContent = String(target);
      return;
    }
    var start = performance.now();
    function frame(now) {
      var t = Math.min(1, (now - start) / 900);
      var eased = 1 - Math.pow(1 - t, 3);
      figure.textContent = String(Math.round(target * eased));
      if (t < 1) requestAnimationFrame(frame);
    }
    requestAnimationFrame(frame);
  }

  function paintCounts(totals) {
    var best = 0;
    var sum = 0;
    Object.keys(labels).forEach(function (key) {
      if (totals[key] > best) best = totals[key];
      sum += totals[key] || 0;
    });
    paintFigure(sum);
    counts.querySelectorAll("[data-platform]").forEach(function (item) {
      var key = item.getAttribute("data-platform");
      var total = totals[key] || 0;
      var count = item.querySelector(".plat-count");
      if (count) count.textContent = String(total);
      item.classList.toggle("is-lead", best > 0 && total === best);
      item.setAttribute("aria-label", labels[key] + ", " + total + " GitHub downloads");
    });
    if (!leader || best < 1) return;
    var tied = Object.keys(labels).filter(function (key) { return totals[key] === best; });
    leader.hidden = false;
    leader.textContent = tied.length === 1
      ? labels[tied[0]] + " is the one people download most."
      : tied.map(function (key) { return labels[key]; }).join(" and ") + " are downloaded equally.";
  }

  function readPage(url) {
    return fetch(url, { headers: { Accept: "application/vnd.github+json" } }).then(function (res) {
      if (!res.ok) throw new Error(String(res.status));
      return res.json().then(function (releases) {
        return { releases: releases, link: res.headers.get("Link") || "" };
      });
    });
  }

  function collect(url, totals) {
    return readPage(url).then(function (result) {
      (result.releases || []).forEach(function (release) {
        (release.assets || []).forEach(function (asset) {
          var key = platformOf(asset.name);
          if (!labels[key]) return;
          totals[key] += asset.download_count || 0;
        });
      });
      var next = /<([^>]+)>;\s*rel="next"/.exec(result.link);
      if (next) return collect(next[1], totals);
      return totals;
    });
  }

  if (counts && window.fetch) {
    collect(
      "https://api.github.com/repos/AInsiders/stillseal/releases?per_page=100",
      { windows: 0, linux: 0, android: 0 }
    ).then(paintCounts).catch(function () {});
  }
})();
