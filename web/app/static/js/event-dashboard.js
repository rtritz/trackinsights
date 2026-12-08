document.addEventListener('DOMContentLoaded', () => {
  const dataElement = document.getElementById('event-chart-data');
  if (!dataElement) {
    return;
  }

  const chartData = JSON.parse(dataElement.textContent || '{}');
  const isFieldEvent = chartData.eventType === 'Field';
  const analyticsGrid = document.querySelector('.dashboard-analytics-grid');
  const cutoffRanges = isFieldEvent
    ? []
    : Array.from(document.querySelectorAll('.cutoff-range'));
  const updateCutoffLayout = () => {
    if (!analyticsGrid || !cutoffRanges.length) return;
    analyticsGrid.classList.remove('has-long-cutoffs');
    cutoffRanges.forEach(range => range.classList.remove('is-compact'));

    const crampedRanges = cutoffRanges.filter(range => {
      const style = window.getComputedStyle(range);
      const lineHeight = Number.parseFloat(style.lineHeight);
      const wraps = Number.isFinite(lineHeight)
        && range.getBoundingClientRect().height > lineHeight * 1.5;
      return range.scrollWidth > range.clientWidth + 1 || wraps;
    });
    if (crampedRanges.length) {
      analyticsGrid.classList.add('has-long-cutoffs');
      crampedRanges.forEach(range => range.classList.add('is-compact'));
    }
  };
  updateCutoffLayout();
  window.addEventListener('resize', updateCutoffLayout);
  if (document.fonts?.ready) document.fonts.ready.then(updateCutoffLayout);

  const distributionAxisTitle = (data) => isFieldEvent
    ? 'Distance'
    : 'Time';
  const trendAxisTitle = isFieldEvent
    ? 'Median distance (inches)'
    : 'Median time (seconds)';
  const markLabel = (value) => {
    if (isFieldEvent) {
      const inches = Number(value);
      const feet = Math.floor(inches / 12);
      const remainder = inches - feet * 12;
      return `${feet}'${remainder.toFixed(2).replace(/\.?0+$/, '')}"`;
    }

    const seconds = Number(value);
    if (seconds >= 60) {
      const minutes = Math.floor(seconds / 60);
      return `${minutes}:${(seconds - minutes * 60).toFixed(2).padStart(5, '0')}`;
    }
    return `${seconds.toFixed(2)}s`;
  };
  const distributionCoordinate = (value, data) => {
    const numericValue = Number(value);
    const axisValue = isFieldEvent
      ? numericValue
      : data.distributionUsesMinutes ? numericValue / 60 : numericValue;
    return data.lowerIsBetter ? -axisValue : axisValue;
  };
  const distributionPoints = (data) => {
    const dist = data.distribution;
    if (!dist.labels.length || !dist.bin_width || dist.bin_start === null) return [];
    const hasUnderflow = Boolean(dist.has_underflow);
    const hasOverflow = String(dist.labels[dist.labels.length - 1]).startsWith('>');
    const binCount = dist.labels.length - Number(hasUnderflow) - Number(hasOverflow);
    return dist.counts.map((count, index) => {
      let rawValue;
      if (hasUnderflow && index === 0) {
        rawValue = dist.bin_start - dist.bin_width / 2;
      } else if (hasOverflow && index === dist.counts.length - 1) {
        rawValue = dist.bin_start + binCount * dist.bin_width + dist.bin_width / 2;
      } else {
        const binIndex = index - Number(hasUnderflow);
        rawValue = dist.bin_start + (binIndex + 0.5) * dist.bin_width;
      }
      return {x: distributionCoordinate(rawValue, data), y: Number(count)};
    }).sort((a, b) => a.x - b.x);
  };
  const distributionScaleBounds = (data) => {
    const points = distributionPoints(data);
    if (!points.length) return {min: 0, max: 1};
    let min = points[0].x;
    let max = points[points.length - 1].x;
    const focusMin = data.distribution.focus_min;
    const focusMax = data.distribution.focus_max;
    if (data.lowerIsBetter && Number.isFinite(focusMin) && Number.isFinite(focusMax)) {
      const focusCoordinates = [
        distributionCoordinate(focusMin, data),
        distributionCoordinate(focusMax, data),
      ];
      min = Math.min(...focusCoordinates);
      max = Math.max(...focusCoordinates);
    }
    if (max <= min) return {min: min - 0.5, max: max + 0.5};
    return {min, max};
  };
  const distributionTickStep = (data) => {
    const bounds = distributionScaleBounds(data);
    const range = bounds.max - bounds.min;
    if (range <= 0) return 1;
    // Choose readable time increments in seconds even when the chart coordinate
    // is expressed in minutes. Rounding down keeps the axis from collapsing to
    // only a handful of very large, awkward intervals on longer races.
    if (!isFieldEvent) {
      const secondsRange = range * (data.distributionUsesMinutes ? 60 : 1);
      const targetStep = secondsRange / 8;
      const magnitude = 10 ** Math.floor(Math.log10(targetStep));
      const normalized = targetStep / magnitude;
      const factors = [1, 2, 2.5, 5, 10];
      const factor = [...factors].reverse().find((value) => value <= normalized) || 1;
      const secondsStep = factor * magnitude;
      return secondsStep / (data.distributionUsesMinutes ? 60 : 1);
    }
    const targetStep = range / 12;
    const magnitude = 10 ** Math.floor(Math.log10(targetStep));
    const normalized = targetStep / magnitude;
    const factor = [1, 2, 2.5, 5, 10].find((value) => value >= normalized) || 10;
    return factor * magnitude;
  };
  const distributionCanvas = document.getElementById('event-distribution-chart');
  const distributionFrame = document.getElementById('distribution-chart-frame');
  const distributionEmpty = document.getElementById('distribution-empty');
  const percentileTimes = document.getElementById('event-percentile-times');
  const distributionControls = document.getElementById('distribution-controls');
  const distributionStatus = document.getElementById('distribution-status');
  const trendCanvas = document.getElementById('event-trend-chart');

  const leaderboardControls = document.getElementById('leaderboard-controls');
  if (leaderboardControls) {
    const meetType = document.getElementById('leaderboard-meet-type');
    const season = document.getElementById('leaderboard-season');
    const includeDuplicates = document.getElementById('leaderboard-include-duplicates');
    const results = document.getElementById('leaderboard-results');
    const count = document.getElementById('leaderboard-count');
    const status = document.getElementById('leaderboard-status');
    let pendingRequest = null;
    const loadLeaderboard = async () => {
      pendingRequest?.abort();
      const controller = new AbortController();
      pendingRequest = controller;
      leaderboardControls.setAttribute('aria-busy', 'true');
      status.hidden = true;
      const url = new URL(leaderboardControls.dataset.url, window.location.origin);
      url.searchParams.set('gender', leaderboardControls.dataset.gender);
      url.searchParams.set('meet_type', meetType.value);
      url.searchParams.set('year', season.value);
      url.searchParams.set('include_duplicates', includeDuplicates.checked ? 'true' : 'false');
      try {
        const response = await fetch(url, {signal: controller.signal});
        if (!response.ok) throw new Error(`Leaderboard request failed (${response.status}).`);
        const data = await response.json();
        if (!controller.signal.aborted) {
          results.innerHTML = data.html;
          count.textContent = data.countLabel;
        }
      } catch (error) {
        if (error.name !== 'AbortError') {
          console.warn('Leaderboard could not load:', error);
          status.textContent = 'Unable to update the leaderboard. Please try again.';
          status.hidden = false;
        }
      } finally {
        if (pendingRequest === controller) {
          pendingRequest = null;
          leaderboardControls.removeAttribute('aria-busy');
        }
      }
    };
    meetType.addEventListener('change', loadLeaderboard);
    season.addEventListener('change', loadLeaderboard);
    includeDuplicates.addEventListener('change', loadLeaderboard);
  }

  if (typeof Chart === 'undefined') {
    [distributionCanvas, trendCanvas].forEach((canvas) => {
      if (canvas) {
        canvas.parentElement.textContent = 'Charts could not load. Please refresh to try again.';
      }
    });
    return;
  }

  if (distributionCanvas) {
    const distributionYAxis = (counts) => {
      const peak = Math.max(0, ...counts.map(Number));
      if (peak === 0) return {max: 1, step: 1};
      const magnitude = 10 ** Math.floor(Math.log10(peak / 6));
      const scaledStep = peak / 6 / magnitude;
      const niceStep = scaledStep <= 1.5 ? 1 : scaledStep <= 3.5 ? 2 : scaledStep <= 7.5 ? 5 : 10;
      const step = Math.max(1, niceStep * magnitude);
      return {max: (Math.floor(peak / step) + 1) * step, step};
    };
    let currentData = chartData;
    let distribution = currentData.distribution;
    let distributionCounts = currentData.lowerIsBetter
      ? [...distribution.counts].reverse()
      : distribution.counts;
    let yAxis = distributionYAxis(distributionCounts);
    const xAxisBounds = distributionScaleBounds(currentData);
    const percentileMarkers = {
      id: 'percentileMarkers',
      afterDatasetsDraw(chart) {
        const {ctx, chartArea, scales} = chart;
        if (!chartArea) return;
        const markers = [];
        ctx.save();
        (currentData.percentiles || []).forEach((percentile) => {
          const coordinate = distributionCoordinate(percentile.value, currentData);
          const x = scales.x.getPixelForValue(coordinate);
          if (x < chartArea.left || x > chartArea.right) return;
          const isMedian = percentile.label === '50th';
          const color = isMedian ? '#8c0327' : 'rgba(140, 3, 39, 0.75)';
          ctx.strokeStyle = color;
          ctx.lineWidth = isMedian ? 2 : 1.5;
          ctx.setLineDash(isMedian ? [] : [5, 4]);
          ctx.beginPath();
          ctx.moveTo(x, chartArea.top);
          ctx.lineTo(x, chartArea.bottom);
          ctx.stroke();
          ctx.setLineDash([]);
          markers.push({x, label: `${percentile.label.slice(0, -2)}%`, color});
        });

        ctx.font = '600 9px Arial, sans-serif';
        const labelHeight = 12;
        markers.forEach((marker) => {
          const labelWidth = ctx.measureText(marker.label).width + 8;
          const left = Math.max(
            chartArea.left,
            Math.min(chartArea.right - labelWidth, marker.x - labelWidth / 2),
          );
          let lane = 0;
          while (markers.some((other) => {
            if (other === marker || other.lane !== lane || other.left === undefined) return false;
            return left < other.left + other.width + 3 && left + labelWidth + 3 > other.left;
          })) lane += 1;
          marker.left = left;
          marker.width = labelWidth;
          marker.lane = lane;

          const top = chartArea.top + 2 + lane * 12;
          ctx.fillStyle = 'rgba(255,255,255,.94)';
          ctx.fillRect(left, top, labelWidth, labelHeight);
          ctx.strokeStyle = marker.color;
          ctx.lineWidth = 1;
          ctx.strokeRect(left, top, labelWidth, labelHeight);
          ctx.fillStyle = '#8c0327';
          ctx.textAlign = 'center';
          ctx.textBaseline = 'middle';
          ctx.fillText(marker.label, left + labelWidth / 2, top + labelHeight / 2);
        });
        ctx.restore();
      },
    };
    const distributionAxisTickMarks = {
      id: 'distributionAxisTickMarks',
      afterDraw(chart) {
        const {ctx, chartArea, scales} = chart;
        if (!chartArea || !scales.x) return;
        ctx.save();
        ctx.strokeStyle = 'rgba(71, 85, 105, 0.8)';
        ctx.lineWidth = 1;
        scales.x.ticks.forEach((tick) => {
          const x = scales.x.getPixelForValue(tick.value);
          if (x < chartArea.left || x > chartArea.right) return;
          ctx.beginPath();
          ctx.moveTo(x, chartArea.bottom - 7);
          ctx.lineTo(x, chartArea.bottom + 1);
          ctx.stroke();
        });
        ctx.restore();
      },
    };
    let distributionChart = null;
    let xAxisStep = distributionTickStep(currentData);
    const makeDistributionChart = () => new Chart(distributionCanvas, {
      type: 'line',
      data: {
        datasets: [{
          label: 'Athletes',
          data: distributionPoints(currentData),
          parsing: false,
          borderColor: '#8c0327',
          borderWidth: 2.5,
          backgroundColor: 'rgba(140, 3, 39, 0.14)',
          fill: true,
          tension: 0.45,
          pointRadius: 0,
          pointHoverRadius: 5,
          pointHoverBackgroundColor: '#8c0327',
        }],
      },
      plugins: [percentileMarkers, distributionAxisTickMarks],
      options: {
        maintainAspectRatio: false,
        layout: { padding: { top: 0 } },
        interaction: { mode: 'index', intersect: false },
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: {
              title: (items) => {
                const axisValue = Number(items[0].parsed.x);
                const axisMark = currentData.lowerIsBetter ? -axisValue : axisValue;
                const rawValue = axisMark * (!isFieldEvent && currentData.distributionUsesMinutes ? 60 : 1);
                if (isFieldEvent) return `${markLabel(rawValue)} in`;
                if (rawValue >= 60) {
                  const wholeSeconds = Math.round(rawValue);
                  const minutes = Math.floor(wholeSeconds / 60);
                  const seconds = String(wholeSeconds % 60).padStart(2, '0');
                  return `${minutes}:${seconds} min`;
                }
                return `${rawValue.toFixed(2)} sec`;
              },
              label: (item) => `${item.formattedValue} athlete${Number(item.raw.y) === 1 ? '' : 's'}`,
            },
          },
        },
        scales: {
          x: {
            type: 'linear',
            min: xAxisBounds.min,
            max: xAxisBounds.max,
            title: { display: true, text: distributionAxisTitle(currentData) },
            grid: { display: false },
            afterBuildTicks: (axis) => {
              const min = axis.min;
              const max = axis.max;
              const step = xAxisStep;
              if (!Number.isFinite(step) || step <= 0 || max <= min) return;

              const regularTicks = [];
              const epsilon = step * 1e-8;
              for (let value = Math.ceil((min - epsilon) / step) * step;
                value <= max + epsilon;
                value += step) {
                regularTicks.push(Number(value.toPrecision(12)));
              }

              const nearestGap = (edge) => regularTicks.length
                ? Math.min(...regularTicks.map((value) => Math.abs(edge - value)))
                : Infinity;
              const tickValues = regularTicks.slice();
              // Add a tick at a chart edge only when it would noticeably shorten
              // the final interval. Gaps of 20% or less are visually negligible.
              if (nearestGap(min) > step * 0.2) tickValues.push(min);
              if (nearestGap(max) > step * 0.2) tickValues.push(max);
              axis.ticks = [...new Set(tickValues)]
                .sort((a, b) => a - b)
                .map((value) => ({ value }));
            },
            ticks: {
              stepSize: xAxisStep,
              maxRotation: 0,
              minRotation: 0,
              autoSkip: true,
              maxTicksLimit: 10,
              callback: (value) => {
                if (isFieldEvent) {
                  const totalInches = Math.round(Number(value));
                  const feet = Math.floor(totalInches / 12);
                  const inches = String(totalInches - feet * 12).padStart(2, '0');
                  return `${feet}'${inches}"`;
                }
                if (!isFieldEvent && currentData.distributionUsesMinutes) {
                  const totalSeconds = Math.round(Math.abs(value) * 60);
                  const minutes = Math.floor(totalSeconds / 60);
                  const seconds = String(totalSeconds % 60).padStart(2, '0');
                  return `${minutes}:${seconds}`;
                }
                const displayedValue = currentData.lowerIsBetter ? Math.abs(value) : value;
                const precision = [0, 1, 2, 3].find((places) => Number.isInteger(xAxisStep * (10 ** places))) ?? 3;
                return String(Number(displayedValue.toFixed(precision)));
              },
            },
          },
          y: {
            beginAtZero: true,
            max: yAxis.max,
            ticks: { precision: 0, stepSize: yAxis.step },
          },
        },
      },
    });
    if (distributionPoints(currentData).length) distributionChart = makeDistributionChart();

    const updateDistribution = (data) => {
      currentData = data;
      distribution = data.distribution;
      distributionCounts = data.lowerIsBetter
        ? [...distribution.counts].reverse()
        : distribution.counts;
      yAxis = distributionYAxis(distributionCounts);
      xAxisStep = distributionTickStep(data);
      const nextXAxisBounds = distributionScaleBounds(data);

      const percentileCards = data.percentiles.map((percentile) => {
        const card = document.createElement('div');
        const label = document.createElement('p');
        label.className = 'percentile-label font-impact text-base-content/60';
        label.textContent = `${percentile.label} percentile`;
        const value = document.createElement('p');
        value.className = 'percentile-value font-impact italic text-primary';
        value.textContent = percentile.display;
        if (!isFieldEvent) {
          const unit = document.createElement('span');
          unit.className = 'ml-1 text-sm not-italic text-base-content/55';
          unit.textContent = Number(percentile.value) >= 60 ? 'min' : 'sec';
          value.appendChild(unit);
        }
        card.append(label, value);
        return card;
      });
      percentileTimes.replaceChildren(...percentileCards);
      percentileTimes.hidden = percentileCards.length === 0;

      const hasData = distributionPoints(data).length > 0;
      distributionFrame.hidden = !hasData;
      distributionEmpty.hidden = hasData;
      if (!hasData) {
        distributionChart?.destroy();
        distributionChart = null;
        return;
      }
      if (!distributionChart) {
        distributionChart = makeDistributionChart();
        return;
      }
      distributionChart.data.datasets[0].data = distributionPoints(data);
      distributionChart.options.scales.x.min = nextXAxisBounds.min;
      distributionChart.options.scales.x.max = nextXAxisBounds.max;
      distributionChart.options.scales.x.ticks.stepSize = xAxisStep;
      distributionChart.options.scales.x.title.text = distributionAxisTitle(data);
      distributionChart.options.scales.y.max = yAxis.max;
      distributionChart.options.scales.y.ticks.stepSize = yAxis.step;
      distributionChart.update();
    };

    if (distributionControls) {
      const meetType = document.getElementById('distribution-meet-type');
      const season = document.getElementById('distribution-season');
      let pendingRequest = null;
      const loadDistribution = async () => {
        pendingRequest?.abort();
        const controller = new AbortController();
        pendingRequest = controller;
        distributionControls.setAttribute('aria-busy', 'true');
        distributionStatus.hidden = true;
        const url = new URL(distributionControls.dataset.url, window.location.origin);
        url.searchParams.set('gender', distributionControls.dataset.gender);
        url.searchParams.set('meet_type', meetType.value);
        url.searchParams.set('year', season.value);
        try {
          const response = await fetch(url, {signal: controller.signal});
          if (!response.ok) throw new Error(`Distribution request failed (${response.status}).`);
          const data = await response.json();
          if (!controller.signal.aborted) updateDistribution(data);
        } catch (error) {
          if (error.name !== 'AbortError') {
            console.warn('Distribution could not load:', error);
            distributionStatus.textContent = 'Unable to update the distribution. Please try again.';
            distributionStatus.hidden = false;
          }
        } finally {
          if (pendingRequest === controller) {
            pendingRequest = null;
            distributionControls.removeAttribute('aria-busy');
          }
        }
      };
      meetType.addEventListener('change', loadDistribution);
      season.addEventListener('change', loadDistribution);
    }
  }

  if (trendCanvas && chartData.trend.years.length) {
    const trendChart = new Chart(trendCanvas, {
      type: 'line',
      data: {
        labels: chartData.trend.years,
        datasets: chartData.trend.datasets.map((dataset) => ({
          ...dataset,
          pointRadius: 4,
          pointHoverRadius: 6,
          borderWidth: 2,
        })),
      },
      options: {
        maintainAspectRatio: false,
        interaction: { mode: 'index', intersect: false },
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: {
              label: (item) => `${item.dataset.label}: ${markLabel(item.raw)}`,
            },
          },
        },
        scales: {
          x: { title: { display: true, text: 'Season' } },
          y: {
            reverse: false,
            title: { display: true, text: trendAxisTitle },
            ticks: { callback: (value) => markLabel(value) },
          },
        },
      },
    });

    document.querySelectorAll('.event-trend-toggle').forEach((toggle) => {
      toggle.addEventListener('change', () => {
        const datasetIndex = trendChart.data.datasets.findIndex(
          (dataset) => dataset.label === toggle.dataset.trend,
        );
        if (datasetIndex === -1) {
          return;
        }

        trendChart.setDatasetVisibility(datasetIndex, toggle.checked);
        trendChart.update();
      });
    });
  }
});
