(() => {
  const options = JSON.parse(document.getElementById("options").textContent);
  options.forEach((config, index) => {
    const element = document.getElementById("chart-" + index);
    if (!window.echarts) {
      element.hidden = true;
      element.nextElementSibling.open = true;
      return;
    }
    const chart = echarts.init(element);
    chart.setOption(config);
    new ResizeObserver(() => chart.resize()).observe(element);
  });
})();
