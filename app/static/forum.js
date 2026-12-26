(() => {
  const menu = document.querySelector(".profile-menu");
  document.addEventListener("click", e => {
    if (menu && !menu.contains(e.target)) menu.open = false;
  });
  document.addEventListener("keydown", e => {
    if (menu?.open && e.key === "Escape") {
      menu.open = false;
      menu.querySelector("summary").focus();
    }
  });
  const toast = document.getElementById("toast");
  let timer;
  function notify(text) {
    toast.textContent = text;
    toast.hidden = false;
    clearTimeout(timer);
    timer = setTimeout(() => { toast.hidden = true; }, 2500);
  }

  // The same forms also work without JavaScript.
  document.querySelectorAll("form[data-save]").forEach(form => {
    form.addEventListener("submit", async e => {
      if (form.elements.origin.value === "bookmarks") return;
      e.preventDefault();
      const button = form.querySelector("button");
      const active = form.elements.active;
      button.disabled = true;
      try {
        const response = await fetch(form.action, {method:"POST", body:new FormData(form), headers:{Accept:"application/json"}});
        if (!response.ok || response.redirected) throw new Error();
        const {saved} = await response.json();
        button.classList.toggle("selected", saved);
        button.setAttribute("aria-pressed",String(saved));
        const title = form.closest("article").querySelector("h2").textContent;
        button.setAttribute("aria-label",(saved ? "取消收藏" : "收藏") + "《" + title + "》");
        button.title = saved ? "取消收藏" : "收藏帖子";
        active.value = saved ? "0" : "1";
        notify(saved ? "已加入我的收藏" : "已取消收藏");
      } catch {
        notify("未能更新收藏，请刷新页面重试。");
      } finally {
        button.disabled = false;
      }
    });
  });
})();
