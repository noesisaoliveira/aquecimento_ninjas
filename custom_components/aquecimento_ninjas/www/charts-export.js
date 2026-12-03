const COPY = {
  en: {
    button: "Export charts to XLSX",
    loading: "Preparing workbook…",
    success: "Workbook downloaded",
    noData: "No chart history is available for the last 7 days",
    failed: "Could not export chart history",
    time: "Date and time",
    series: "Series",
    value: "Value",
    unit: "Unit",
    entity: "Entity ID",
    date: "Date",
    rooms24h: "Rooms - temperature and target (24h)",
    humidity24h: "Humidity - rooms (24h)",
    boiler24h: "Boiler - temperature and target (24h)",
    temperatureWeekly: "Temperatures - weekly average",
    humidityWeekly: "Humidity - weekly hourly average",
    boilerHours7d: "Boiler - hours on per day (7 days)",
    valves7d: "Valve batteries (7 days)",
    windows7d: "Open windows (7 days)",
    charts: "Charts",
    noCharts: "No numeric chart data is available",
  },
  pt: {
    button: "Exportar gráficos para XLSX",
    loading: "A preparar o ficheiro…",
    success: "Ficheiro transferido",
    noData: "Não há histórico dos gráficos nos últimos 7 dias",
    failed: "Não foi possível exportar o histórico",
    time: "Data e hora",
    series: "Série",
    value: "Valor",
    unit: "Unidade",
    entity: "Entidade",
    date: "Data",
    rooms24h: "Divisões - temperatura e objetivo (24h)",
    humidity24h: "Humidade - divisões (24h)",
    boiler24h: "Caldeira - temperatura e objetivo (24h)",
    temperatureWeekly: "Temperaturas - média semanal",
    humidityWeekly: "Humidade - média horária semanal",
    boilerHours7d: "Caldeira - horas ligada por dia (7 dias)",
    valves7d: "Baterias das válvulas (7 dias)",
    windows7d: "Janelas abertas (7 dias)",
    charts: "Gráficos",
    noCharts: "Não há dados numéricos para criar gráficos",
  },
};

const XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
const CHART_GROUPS = [
  "rooms24h", "humidity24h", "boiler24h", "temperatureWeekly",
  "humidityWeekly", "boilerHours7d", "valves7d", "windows7d",
];
const HISTORY_GROUPS = new Set([
  "rooms24h", "humidity24h", "boiler24h", "valves7d", "windows7d",
]);
const LAST_24_HOUR_GROUPS = new Set(["rooms24h", "humidity24h", "boiler24h"]);
const TEMPERATURE_GROUPS = new Set(["rooms24h", "boiler24h", "temperatureWeekly"]);
const STATISTICS_GROUPS = {
  temperatureWeekly: { period: "hour", type: "mean" },
  humidityWeekly: { period: "hour", type: "mean" },
  boilerHours7d: { period: "day", type: "change" },
};
const CHART_BUCKET_MS = 60 * 1000;

function xmlEscape(value) {
  return String(value ?? "").replace(/[&<>"']/g, (character) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&apos;",
  })[character]);
}

function columnName(index) {
  let name = "";
  while (index > 0) {
    index -= 1;
    name = String.fromCharCode(65 + (index % 26)) + name;
    index = Math.floor(index / 26);
  }
  return name;
}

function normalizeHistory(histories, entityIds) {
  const entries = Array.isArray(histories)
    ? histories.map((points, index) => [entityIds[index], points])
    : Object.entries(histories || {});
  return entries.flatMap(([entity, points]) => (points || []).map((point) => {
    const rawTimestamp = point.last_changed ?? point.last_updated ?? point.lu;
    const timestamp = typeof rawTimestamp === "number" && rawTimestamp < 1e12
      ? rawTimestamp * 1000
      : rawTimestamp;
    return {
      entity: point.entity_id || entity,
      timestamp,
      state: point.state ?? point.s,
      attributes: point.attributes || point.a || {},
    };
  }));
}

function excelDate(date) {
  return date.getTime() / 86400000 + 25569;
}

function expandStepSeries(timestamps, series) {
  const expandedTimestamps = [];
  const expandedSeries = series.map((item) => ({ ...item, values: [] }));
  let previousValues = series.map(() => null);
  timestamps.forEach((timestamp, rowIndex) => {
    const values = series.map((item) => item.values[rowIndex]);
    const changed = values.some((value, index) => !Object.is(value, previousValues[index]));
    if (rowIndex > 0 && changed) {
      expandedTimestamps.push(timestamp);
      expandedSeries.forEach((item, index) => item.values.push(previousValues[index]));
    }
    expandedTimestamps.push(timestamp);
    expandedSeries.forEach((item, index) => item.values.push(values[index]));
    previousValues = values;
  });
  return { timestamps: expandedTimestamps, series: expandedSeries };
}

function chartPart(spec, chartIndex, copy) {
  const sheet = `'${spec.sheetName}'`;
  const lastRow = spec.timestamps.length + 1;
  const categoryFormula = `${sheet}!$A$2:$A$${lastRow}`;
  const axisCategory = 65000 + chartIndex * 2;
  const axisValue = axisCategory + 1;
  const colors = [
    "4269D0", "F4BD4A", "FF725C", "6CC5B0", "A463F2", "FF8AB7",
    "9C6B4E", "97BBF5", "01AB63",
  ];
  const textProperties = `<c:txPr><a:bodyPr/><a:lstStyle/><a:p><a:pPr><a:defRPr><a:solidFill><a:srgbClr val="E1E1E1"/></a:solidFill></a:defRPr></a:pPr><a:endParaRPr lang="en-US"/></a:p></c:txPr>`;
  const categoryPoints = spec.timestamps.map((timestamp, index) => {
    const value = spec.categories ? xmlEscape(spec.categories[index]) : excelDate(timestamp).toFixed(8);
    return `<c:pt idx="${index}"><c:v>${value}</c:v></c:pt>`;
  }).join("");
  const categoryCache = spec.categories
    ? `<c:cat><c:strRef><c:f>${categoryFormula}</c:f><c:strCache><c:ptCount val="${spec.timestamps.length}"/>${categoryPoints}</c:strCache></c:strRef></c:cat>`
    : `<c:cat><c:numRef><c:f>${categoryFormula}</c:f><c:numCache><c:formatCode>dd/mm hh:mm</c:formatCode><c:ptCount val="${spec.timestamps.length}"/>${categoryPoints}</c:numCache></c:numRef></c:cat>`;
  const series = spec.series.map((item, index) => {
    const column = columnName(index + 2);
    const valueFormula = `${sheet}!$${column}$2:$${column}$${lastRow}`;
    const values = item.values.map((value, pointIndex) => (
      typeof value === "number" && Number.isFinite(value)
        ? `<c:pt idx="${pointIndex}"><c:v>${value}</c:v></c:pt>`
        : ""
    )).join("");
    const color = colors[index % colors.length];
    const seriesStyle = spec.chartType === "column"
      ? `<c:spPr><a:solidFill><a:srgbClr val="${color}"/></a:solidFill><a:ln><a:noFill/></a:ln></c:spPr>`
      : `<c:spPr><a:ln w="12700"><a:solidFill><a:srgbClr val="${color}"/></a:solidFill></a:ln></c:spPr>`;
    const lineOptions = spec.chartType === "column"
      ? ""
      : '<c:marker><c:symbol val="none"/></c:marker>';
    const lineSmoothing = spec.chartType === "column" ? "" : '<c:smooth val="0"/>';
    return `<c:ser><c:idx val="${index}"/><c:order val="${index}"/><c:tx><c:strRef><c:f>${sheet}!$${column}$1</c:f><c:strCache><c:ptCount val="1"/><c:pt idx="0"><c:v>${xmlEscape(item.header)}</c:v></c:pt></c:strCache></c:strRef></c:tx>${seriesStyle}${lineOptions}${categoryCache}<c:val><c:numRef><c:f>${valueFormula}</c:f><c:numCache><c:formatCode>General</c:formatCode><c:ptCount val="${spec.timestamps.length}"/>${values}</c:numCache></c:numRef></c:val>${lineSmoothing}</c:ser>`;
  }).join("");
  const chartType = spec.chartType === "column"
    ? `<c:barChart><c:barDir val="col"/><c:grouping val="clustered"/><c:varyColors val="0"/>${series}<c:gapWidth val="55"/><c:axId val="${axisCategory}"/><c:axId val="${axisValue}"/></c:barChart>`
    : `<c:lineChart><c:grouping val="standard"/><c:varyColors val="0"/>${series}<c:axId val="${axisCategory}"/><c:axId val="${axisValue}"/></c:lineChart>`;
  const is24Hours = spec.group.endsWith("24h");
  const categoryAxis = spec.categories
    ? `<c:catAx><c:axId val="${axisCategory}"/><c:scaling><c:orientation val="minMax"/></c:scaling><c:delete val="0"/><c:axPos val="b"/><c:numFmt formatCode="@" sourceLinked="0"/><c:majorTickMark val="none"/><c:minorTickMark val="none"/><c:tickLblPos val="nextTo"/><c:crossAx val="${axisValue}"/><c:crosses val="autoZero"/><c:auto val="1"/><c:lblOffset val="100"/><c:noMultiLvlLbl val="1"/>${textProperties}</c:catAx>`
    : `<c:dateAx><c:axId val="${axisCategory}"/><c:scaling><c:orientation val="minMax"/></c:scaling><c:delete val="0"/><c:axPos val="b"/><c:numFmt formatCode="${is24Hours ? "hh:mm AM/PM" : "dd/mm"}" sourceLinked="0"/><c:majorTickMark val="none"/><c:minorTickMark val="none"/><c:tickLblPos val="nextTo"/><c:crossAx val="${axisValue}"/><c:crosses val="autoZero"/><c:auto val="1"/><c:lblOffset val="100"/><c:baseTimeUnit val="days"/><c:majorUnit val="${is24Hours ? "0.0833333" : "1"}"/><c:majorTimeUnit val="days"/>${textProperties}</c:dateAx>`;
  const axisRange = Number.isFinite(spec.yMin) && Number.isFinite(spec.yMax)
    ? `<c:max val="${spec.yMax}"/><c:min val="${spec.yMin}"/>`
    : "";
  const axisMajorUnit = spec.yMajorUnit ? `<c:majorUnit val="${spec.yMajorUnit}"/>` : "";
  const valueAxisTitle = spec.yAxisTitle
    ? `<c:title><c:tx><c:rich><a:bodyPr/><a:lstStyle/><a:p><a:pPr><a:defRPr/></a:pPr><a:r><a:rPr lang="en-US" sz="900"><a:solidFill><a:srgbClr val="E1E1E1"/></a:solidFill></a:rPr><a:t>${xmlEscape(spec.yAxisTitle)}</a:t></a:r><a:endParaRPr lang="en-US"/></a:p></c:rich></c:tx><c:overlay val="0"/></c:title>`
    : "";
  const legend = spec.series.length > 1
    ? `<c:legend><c:legendPos val="b"/><c:layout/><c:overlay val="0"/>${textProperties}</c:legend>`
    : "";
  const areaStyle = `<c:spPr><a:solidFill><a:srgbClr val="1B1B1B"/></a:solidFill><a:ln><a:noFill/></a:ln></c:spPr>`;
  return `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><c:chartSpace xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><c:date1904 val="0"/><c:lang val="en-US"/><c:roundedCorners val="0"/><c:chart><c:title><c:tx><c:rich><a:bodyPr/><a:lstStyle/><a:p><a:pPr><a:defRPr/></a:pPr><a:r><a:rPr lang="en-US" sz="1400" b="1"><a:solidFill><a:srgbClr val="E1E1E1"/></a:solidFill></a:rPr><a:t>${xmlEscape(copy[spec.group])}</a:t></a:r><a:endParaRPr lang="en-US"/></a:p></c:rich></c:tx><c:overlay val="0"/></c:title><c:plotArea><c:layout/>${chartType}${categoryAxis}<c:valAx><c:axId val="${axisValue}"/><c:scaling><c:orientation val="minMax"/>${axisRange}</c:scaling><c:delete val="0"/><c:axPos val="l"/><c:majorGridlines><c:spPr><a:ln w="6350"><a:solidFill><a:srgbClr val="363636"/></a:solidFill></a:ln></c:spPr></c:majorGridlines>${valueAxisTitle}<c:numFmt formatCode="${spec.yMajorUnit ? "0" : "0.0"}" sourceLinked="0"/>${axisMajorUnit}<c:majorTickMark val="none"/><c:minorTickMark val="none"/><c:tickLblPos val="nextTo"/><c:crossAx val="${axisCategory}"/><c:crosses val="autoZero"/><c:crossBetween val="between"/>${textProperties}</c:valAx>${areaStyle}</c:plotArea>${legend}<c:plotVisOnly val="1"/><c:dispBlanksAs val="gap"/><c:showDLblsOverMax val="0"/></c:chart>${areaStyle}</c:chartSpace>`;
}

function drawingPart(chartSpecs) {
  const anchors = chartSpecs.map((_, index) => {
    const startRow = 2 + index * 18;
    const endRow = startRow + 15;
    const relId = `rId${index + 1}`;
    return `<xdr:twoCellAnchor editAs="oneCell"><xdr:from><xdr:col>0</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>${startRow}</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:from><xdr:to><xdr:col>16</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>${endRow}</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:to><xdr:graphicFrame macro=""><xdr:nvGraphicFramePr><xdr:cNvPr id="${index + 2}" name="Chart ${index + 1}"/><xdr:cNvGraphicFramePr/></xdr:nvGraphicFramePr><xdr:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/></xdr:xfrm><a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/chart"><c:chart r:id="${relId}"/></a:graphicData></a:graphic></xdr:graphicFrame><xdr:clientData/></xdr:twoCellAnchor>`;
  }).join("");
  return `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><xdr:wsDr xmlns:xdr="http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart">${anchors}</xdr:wsDr>`;
}

class AquecimentoNinjasChartExport extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._xlsxPromise = null;
    this._fflatePromise = null;
  }

  setConfig(config) {
    this._config = config || {};
    this._render();
  }

  set hass(hass) {
    const firstHass = !this._hass;
    this._hass = hass;
    if (firstHass) this._render();
  }

  get hass() {
    return this._hass;
  }

  getCardSize() {
    return 1;
  }

  _render() {
    if (!this.shadowRoot || !this._config) return;
    const copy = COPY[this._config.language] || COPY.en;
    this.shadowRoot.innerHTML = `
      <style>
        :host{display:block}
        ha-card{padding:12px}
        .row{display:flex;align-items:center;gap:12px;min-height:42px;flex-wrap:wrap}
        button{display:inline-flex;align-items:center;justify-content:center;gap:8px;min-height:40px;padding:0 16px;border:0;border-radius:8px;background:var(--primary-color);color:var(--text-primary-color,#fff);font:inherit;font-weight:600;cursor:pointer}
        button:disabled{opacity:.55;cursor:progress}
        button:focus-visible{outline:2px solid var(--primary-text-color);outline-offset:2px}
        ha-icon{--mdc-icon-size:20px}
        .status{color:var(--secondary-text-color);font-size:13px}
      </style>
      <ha-card>
        <div class="row">
          <button type="button" ${this._hass ? "" : "disabled"}>
            <ha-icon icon="mdi:file-excel-outline"></ha-icon><span>${copy.button}</span>
          </button>
          <span class="status" role="status" aria-live="polite"></span>
        </div>
      </ha-card>`;
    this.shadowRoot.querySelector("button")?.addEventListener("click", () => {
      void this._export();
    });
  }

  async _loadExcelJS() {
    if (window.ExcelJS?.Workbook) return;
    if (!this._xlsxPromise) {
      this._xlsxPromise = new Promise((resolve, reject) => {
        const script = document.createElement("script");
        script.src = "/aquecimento_ninjas/exceljs.min.js";
        script.onload = () => window.ExcelJS?.Workbook
          ? resolve()
          : reject(new Error("ExcelJS did not load"));
        script.onerror = () => reject(new Error("ExcelJS could not be loaded"));
        document.head.append(script);
      });
    }
    await this._xlsxPromise;
  }

  async _loadFflate() {
    if (window.fflate?.unzipSync) return;
    if (!this._fflatePromise) {
      this._fflatePromise = new Promise((resolve, reject) => {
        const script = document.createElement("script");
        script.src = "/aquecimento_ninjas/fflate.js";
        script.onload = () => window.fflate?.unzipSync
          ? resolve()
          : reject(new Error("fflate did not load"));
        script.onerror = () => reject(new Error("fflate could not be loaded"));
        document.head.append(script);
      });
    }
    await this._fflatePromise;
  }

  async _addNativeCharts(buffer, chartsSheetId, chartSpecs) {
    if (!chartSpecs.length) return buffer;
    await this._loadFflate();
    const zip = window.fflate;
    const files = zip.unzipSync(new Uint8Array(buffer));
    const worksheetPath = `xl/worksheets/sheet${chartsSheetId}.xml`;
    let worksheet = zip.strFromU8(files[worksheetPath]);
    if (!worksheet?.includes("</worksheet>")) {
      throw new Error("Could not add charts to the workbook");
    }
    worksheet = worksheet.replace("</worksheet>", '<drawing r:id="rId1"/></worksheet>');
    files[worksheetPath] = zip.strToU8(worksheet);

    const chartRelationships = chartSpecs.map((_, index) => (
      `<Relationship Id="rId${index + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/chart" Target="../charts/chart${index + 1}.xml"/>`
    )).join("");
    const relationshipsPath = `xl/worksheets/_rels/sheet${chartsSheetId}.xml.rels`;
    files[relationshipsPath] = zip.strToU8(
      `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/drawing" Target="../drawings/drawing1.xml"/></Relationships>`
    );
    files["xl/drawings/drawing1.xml"] = zip.strToU8(drawingPart(chartSpecs));
    files["xl/drawings/_rels/drawing1.xml.rels"] = zip.strToU8(
      `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">${chartRelationships}</Relationships>`
    );
    chartSpecs.forEach((spec, index) => {
      files[`xl/charts/chart${index + 1}.xml`] = zip.strToU8(
        chartPart(spec, index, COPY[this._config.language] || COPY.en)
      );
    });

    const contentTypes = zip.strFromU8(files["[Content_Types].xml"]);
    const overrides = `<Override PartName="/xl/drawings/drawing1.xml" ContentType="application/vnd.openxmlformats-officedocument.drawing+xml"/>${chartSpecs.map((_, index) => `<Override PartName="/xl/charts/chart${index + 1}.xml" ContentType="application/vnd.openxmlformats-officedocument.drawingml.chart+xml"/>`).join("")}`;
    files["[Content_Types].xml"] = zip.strToU8(
      contentTypes.replace("</Types>", `${overrides}</Types>`)
    );
    return zip.zipSync(files, { level: 6 });
  }

  async _export() {
    if (!this._hass) return;
    const copy = COPY[this._config.language] || COPY.en;
    const button = this.shadowRoot.querySelector("button");
    const status = this.shadowRoot.querySelector(".status");
    const series = (this._config.series || []).filter((item) => item.entity);
    if (!series.length) {
      status.textContent = copy.noData;
      return;
    }

    button.disabled = true;
    status.textContent = copy.loading;
    try {
      const end = new Date();
      const start = new Date(end.getTime() - 7 * 24 * 60 * 60 * 1000);
      const histories = await this._hass.callWS({
        type: "history/history_during_period",
        start_time: start.toISOString(),
        end_time: end.toISOString(),
        entity_ids: [...new Set(series.map((item) => item.entity))],
        minimal_response: false,
        significant_changes_only: false,
        no_attributes: false,
      });

      const byEntity = new Map();
      for (const item of series) {
        const entitySeries = byEntity.get(item.entity) || [];
        entitySeries.push(item);
        byEntity.set(item.entity, entitySeries);
      }
      const groups = new Map(CHART_GROUPS.map((group) => [group, []]));
      const entityIds = [...new Set(series.map((item) => item.entity))];
      for (const point of normalizeHistory(histories, entityIds)) {
        const entitySeries = byEntity.get(point.entity);
        if (!entitySeries) continue;
        const timestamp = new Date(point.timestamp);
        if (Number.isNaN(timestamp.getTime())) continue;
        for (const item of entitySeries) {
          const raw = item.attribute ? point.attributes[item.attribute] : point.state;
          if (raw == null || raw === "unknown" || raw === "unavailable") continue;
          const numericValue = Number(raw);
          const value = item.binary_state
            ? raw === "on" ? 1 : raw === "off" ? 0 : null
            : String(raw).trim() !== "" && Number.isFinite(numericValue)
              ? numericValue
              : String(raw);
          if (value == null) continue;
          for (const group of item.groups || (item.group ? [item.group] : [])) {
            if (!HISTORY_GROUPS.has(group)) continue;
            const groupStart = LAST_24_HOUR_GROUPS.has(group)
              ? end.getTime() - 24 * 60 * 60 * 1000
              : start.getTime();
            if (timestamp.getTime() < groupStart) continue;
            groups.get(group).push({
              timestamp,
              key: `${item.entity}|${item.attribute || ""}`,
              name: item.name,
              value,
              unit: point.attributes.unit_of_measurement || "",
              entity: item.entity,
              dashed: item.dashed || false,
            });
          }
        }
      }

      for (const [group, statistic] of Object.entries(STATISTICS_GROUPS)) {
        const groupSeries = series.filter((item) => (item.groups || []).includes(group));
        if (!groupSeries.length) continue;
        const statisticIds = [...new Set(groupSeries.map((item) => item.entity))];
        const statistics = await this._hass.callWS({
          type: "recorder/statistics_during_period",
          start_time: start.toISOString(),
          end_time: end.toISOString(),
          statistic_ids: statisticIds,
          period: statistic.period,
          types: [statistic.type],
        });
        for (const item of groupSeries) {
          for (const point of statistics[item.entity] || []) {
            const timestamp = new Date(point.start);
            const value = point[statistic.type];
            if (Number.isNaN(timestamp.getTime()) || typeof value !== "number") continue;
            groups.get(group).push({
              timestamp,
              key: `${item.entity}|${item.attribute || ""}`,
              name: item.name,
              value,
              unit: this._hass.states?.[item.entity]?.attributes?.unit_of_measurement || "",
              entity: item.entity,
            });
          }
        }
      }

      const total = [...groups.values()].reduce((count, rows) => count + rows.length, 0);
      if (!total) {
        status.textContent = copy.noData;
        return;
      }

      await this._loadExcelJS();
      const workbook = new window.ExcelJS.Workbook();
      workbook.creator = "Ninjas Aquecimento";
      workbook.created = end;
      const chartSpecs = [];
      for (const group of CHART_GROUPS) {
        const groupStart = LAST_24_HOUR_GROUPS.has(group)
          ? end.getTime() - 24 * 60 * 60 * 1000
          : start.getTime();
        const rows = STATISTICS_GROUPS[group]
          ? groups.get(group)
          : groups.get(group).filter((row) => row.timestamp.getTime() >= groupStart);
        if (!rows.length) continue;
        rows.sort((left, right) => left.timestamp - right.timestamp);
        const sheet = workbook.addWorksheet(copy[group]);
        const seriesMap = new Map();
        const timeSet = new Set();
        for (const row of rows) {
          if (typeof row.value !== "number") continue;
          const timestamp = STATISTICS_GROUPS[group]
            ? row.timestamp.getTime()
            : Math.floor(row.timestamp.getTime() / CHART_BUCKET_MS) * CHART_BUCKET_MS;
          timeSet.add(timestamp);
          if (!seriesMap.has(row.key)) {
            seriesMap.set(row.key, {
              name: row.name,
              unit: row.unit,
              values: new Map(),
            });
          }
          seriesMap.get(row.key).values.set(timestamp, row.value);
        }
        const timestamps = [...timeSet].sort((left, right) => left - right);
        const seriesOrder = new Map(
          series.map((item, index) => [`${item.entity}|${item.attribute || ""}`, index])
        );
        const dataSeries = [...seriesMap.entries()]
          .sort(([left], [right]) => (
            (seriesOrder.get(left) ?? Number.MAX_SAFE_INTEGER)
            - (seriesOrder.get(right) ?? Number.MAX_SAFE_INTEGER)
          ))
          .map(([key, item], index) => {
          let previousValue = null;
          const values = timestamps.map((timestamp) => {
            if (item.values.has(timestamp)) previousValue = item.values.get(timestamp);
            return HISTORY_GROUPS.has(group) ? previousValue : item.values.get(timestamp) ?? null;
          });
          return {
            key,
            name: item.name,
            header: item.unit ? `${item.name} (${item.unit})` : item.name,
            values,
            column: index + 2,
          };
        });
        if (!dataSeries.length || !timestamps.length) {
          workbook.removeWorksheet(sheet.id);
          continue;
        }

        const chartData = HISTORY_GROUPS.has(group)
          ? expandStepSeries(timestamps, dataSeries)
          : { timestamps, series: dataSeries };
        const categories = group === "boilerHours7d"
          ? timestamps.map((timestamp) => {
            const date = new Date(timestamp);
            return `${String(date.getDate()).padStart(2, "0")}/${String(date.getMonth() + 1).padStart(2, "0")}`;
          })
          : null;
        sheet.columns = [
          { header: categories ? copy.date : copy.time, key: "timestamp", width: categories ? 14 : 22 },
          ...chartData.series.map((item, index) => ({
            header: item.header,
            key: `series${index + 1}`,
            width: 22,
          })),
        ];
        sheet.addRows(chartData.timestamps.map((timestamp, rowIndex) => {
          const row = { timestamp: categories ? categories[rowIndex] : new Date(timestamp) };
          chartData.series.forEach((item, index) => {
            row[`series${index + 1}`] = item.values[rowIndex];
          });
          return row;
        }));
        sheet.getColumn(1).numFmt = categories ? "@" : "yyyy-mm-dd hh:mm:ss";
        chartSpecs.push({
          group,
          sheetName: sheet.name,
          timestamps: chartData.timestamps.map((timestamp) => new Date(timestamp)),
          series: chartData.series,
          ...(() => {
            if (!TEMPERATURE_GROUPS.has(group)) return {};
            const values = chartData.series.flatMap((item) => item.values)
              .filter((value) => typeof value === "number" && Number.isFinite(value));
            if (!values.length) return {};
            return {
              yMin: Math.floor(Math.min(...values)) - 1,
              yMax: Math.ceil(Math.max(...values)) + 1,
              yMajorUnit: 1,
              yAxisTitle: dataSeries.find((item) => item.unit)?.unit || "°C",
            };
          })(),
          ...(categories ? { categories, chartType: "column" } : {}),
        });
        sheet.getRow(1).font = { bold: true, color: { argb: "FFFFFFFF" } };
        sheet.getRow(1).fill = {
          type: "pattern",
          pattern: "solid",
          fgColor: { argb: "FF087E8B" },
        };
        sheet.autoFilter = `A1:${columnName(sheet.columnCount)}${sheet.rowCount}`;
        sheet.views = [{ state: "frozen", ySplit: 1 }];
      }

      const chartsSheet = workbook.addWorksheet(copy.charts);
      chartsSheet.getCell("A1").value = copy.charts;
      chartsSheet.getCell("A1").font = { bold: true, size: 16 };
      chartsSheet.views = [{ showGridLines: false }];
      workbook.views = [{ activeTab: chartsSheet.id - 1, firstSheet: 0, visibility: "visible" }];
      if (!chartSpecs.length) chartsSheet.getCell("A3").value = copy.noCharts;

      const buffer = await workbook.xlsx.writeBuffer();
      const chartedBuffer = await this._addNativeCharts(buffer, chartsSheet.id, chartSpecs);
      const url = URL.createObjectURL(new Blob([chartedBuffer], { type: XLSX_MIME }));
      const link = document.createElement("a");
      link.href = url;
      link.download = `aquecimento-ninjas-graficos-${end.toISOString().slice(0, 10)}.xlsx`;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      status.textContent = copy.success;
    } catch (error) {
      status.textContent = `${copy.failed}: ${error.message || error}`;
    } finally {
      button.disabled = false;
    }
  }
}

customElements.define("aquecimento-ninjas-chart-export", AquecimentoNinjasChartExport);