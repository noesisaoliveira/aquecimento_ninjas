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
    temperature: "Temperatures",
    humidity: "Humidity",
    boiler: "Boiler hours",
    battery: "Battery (%)",
    window: "Windows (0 closed, 1 open)",
    other: "Other readings",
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
    temperature: "Temperaturas",
    humidity: "Humidade",
    boiler: "Caldeira (horas)",
    battery: "Bateria (%)",
    window: "Janelas (0 fechada, 1 aberta)",
    other: "Outras leituras",
    charts: "Gráficos",
    noCharts: "Não há dados numéricos para criar gráficos",
  },
};

const XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
const CHART_GROUPS = ["temperature", "humidity", "boiler", "battery", "window"];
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

function normalizeHistory(histories, series) {
  const entries = Array.isArray(histories)
    ? histories.map((points, index) => [series[index]?.entity, points])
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

function chartPart(spec, chartIndex, copy) {
  const sheet = `'${spec.sheetName}'`;
  const lastRow = spec.timestamps.length + 1;
  const categoryFormula = `${sheet}!$A$2:$A$${lastRow}`;
  const axisCategory = 65000 + chartIndex * 2;
  const axisValue = axisCategory + 1;
  const colors = ["accent1", "accent2", "accent3", "accent4", "accent5", "accent6"];
  const categoryPoints = spec.timestamps.map((timestamp, index) =>
    `<c:pt idx="${index}"><c:v>${excelDate(timestamp).toFixed(8)}</c:v></c:pt>`
  ).join("");
  const series = spec.series.map((item, index) => {
    const column = columnName(index + 2);
    const valueFormula = `${sheet}!$${column}$2:$${column}$${lastRow}`;
    const values = item.values.map((value, pointIndex) => (
      typeof value === "number" && Number.isFinite(value)
        ? `<c:pt idx="${pointIndex}"><c:v>${value}</c:v></c:pt>`
        : ""
    )).join("");
    return `<c:ser><c:idx val="${index}"/><c:order val="${index}"/><c:tx><c:strRef><c:f>${sheet}!$${column}$1</c:f><c:strCache><c:ptCount val="1"/><c:pt idx="0"><c:v>${xmlEscape(item.header)}</c:v></c:pt></c:strCache></c:strRef></c:tx><c:spPr><a:ln w="28575"><a:solidFill><a:schemeClr val="${colors[index % colors.length]}"/></a:solidFill></a:ln></c:spPr><c:marker><c:symbol val="none"/></c:marker><c:cat><c:numRef><c:f>${categoryFormula}</c:f><c:numCache><c:formatCode>yyyy-mm-dd hh:mm:ss</c:formatCode><c:ptCount val="${spec.timestamps.length}"/>${categoryPoints}</c:numCache></c:numRef></c:cat><c:val><c:numRef><c:f>${valueFormula}</c:f><c:numCache><c:formatCode>General</c:formatCode><c:ptCount val="${spec.timestamps.length}"/>${values}</c:numCache></c:numRef></c:val><c:smooth val="0"/></c:ser>`;
  }).join("");
  return `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><c:chartSpace xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><c:date1904 val="0"/><c:lang val="en-US"/><c:roundedCorners val="0"/><c:chart><c:title><c:tx><c:rich><a:bodyPr/><a:lstStyle/><a:p><a:pPr><a:defRPr/></a:pPr><a:r><a:rPr lang="en-US" sz="1600" b="1"/><a:t>${xmlEscape(copy[spec.group])}</a:t></a:r><a:endParaRPr lang="en-US"/></a:p></c:rich></c:tx><c:overlay val="0"/></c:title><c:plotArea><c:layout/><c:lineChart><c:grouping val="standard"/><c:varyColors val="0"/>${series}<c:axId val="${axisCategory}"/><c:axId val="${axisValue}"/></c:lineChart><c:dateAx><c:axId val="${axisCategory}"/><c:scaling><c:orientation val="minMax"/></c:scaling><c:axPos val="b"/><c:majorUnit val="1"/><c:majorTimeUnit val="days"/><c:numFmt formatCode="dd/mm hh:mm" sourceLinked="0"/><c:tickLblPos val="nextTo"/><c:crossAx val="${axisValue}"/><c:crosses val="autoZero"/><c:auto val="1"/><c:lblOffset val="100"/></c:dateAx><c:valAx><c:axId val="${axisValue}"/><c:scaling><c:orientation val="minMax"/></c:scaling><c:axPos val="l"/><c:majorGridlines/><c:numFmt formatCode="General" sourceLinked="1"/><c:tickLblPos val="nextTo"/><c:crossAx val="${axisCategory}"/><c:crosses val="autoZero"/><c:crossBetween val="between"/></c:valAx></c:plotArea><c:legend><c:legendPos val="b"/><c:layout/></c:legend><c:plotVisOnly val="1"/><c:dispBlanksAs val="gap"/><c:showDLblsOverMax val="0"/></c:chart></c:chartSpace>`;
}

function drawingPart(chartSpecs) {
  const anchors = chartSpecs.map((_, index) => {
    const startRow = 2 + index * 18;
    const endRow = startRow + 16;
    const relId = `rId${index + 1}`;
    return `<xdr:twoCellAnchor editAs="oneCell"><xdr:from><xdr:col>0</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>${startRow}</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:from><xdr:to><xdr:col>12</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>${endRow}</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:to><xdr:graphicFrame macro=""><xdr:nvGraphicFramePr><xdr:cNvPr id="${index + 2}" name="Chart ${index + 1}"/><xdr:cNvGraphicFramePr/></xdr:nvGraphicFramePr><xdr:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/></xdr:xfrm><a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/chart"><c:chart r:id="${relId}"/></a:graphicData></a:graphic></xdr:graphicFrame><xdr:clientData/></xdr:twoCellAnchor>`;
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

      const byEntity = new Map(series.map((item) => [item.entity, item]));
      const groups = new Map([
        ["temperature", []], ["humidity", []], ["boiler", []],
        ["battery", []], ["window", []], ["other", []],
      ]);
      for (const point of normalizeHistory(histories, series)) {
        const item = byEntity.get(point.entity);
        if (!item) continue;
        const timestamp = new Date(point.timestamp);
        const raw = item.attribute ? point.attributes[item.attribute] : point.state;
        if (Number.isNaN(timestamp.getTime()) || raw == null || raw === "unknown" || raw === "unavailable") {
          continue;
        }
        const numericValue = Number(raw);
        const value = item.binary_state
          ? raw === "on" ? 1 : raw === "off" ? 0 : null
          : String(raw).trim() !== "" && Number.isFinite(numericValue)
            ? numericValue
            : String(raw);
        if (value == null) continue;
        const group = groups.has(item.group) ? item.group : "other";
        groups.get(group).push({
          timestamp,
          key: `${item.entity}|${item.attribute || ""}`,
          name: item.name,
          value,
          unit: point.attributes.unit_of_measurement || "",
          entity: item.entity,
        });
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
      for (const group of [...CHART_GROUPS, "other"]) {
        const rows = groups.get(group);
        if (!rows.length) continue;
        rows.sort((left, right) => left.timestamp - right.timestamp);
        const sheet = workbook.addWorksheet(copy[group]);
        if (group === "other") {
          sheet.columns = [
            { header: copy.time, key: "timestamp", width: 22 },
            { header: copy.series, key: "name", width: 26 },
            { header: copy.value, key: "value", width: 16 },
            { header: copy.unit, key: "unit", width: 12 },
            { header: copy.entity, key: "entity", width: 40 },
          ];
          sheet.addRows(rows);
        } else {
          const seriesMap = new Map();
          const timeSet = new Set();
          for (const row of rows) {
            if (typeof row.value !== "number") continue;
            const timestamp = Math.floor(row.timestamp.getTime() / CHART_BUCKET_MS) * CHART_BUCKET_MS;
            timeSet.add(timestamp);
            if (!seriesMap.has(row.key)) {
              const label = group === "window" ? `${row.name} (${copy.window})` : row.name;
              seriesMap.set(row.key, { name: label, unit: row.unit, values: new Map() });
            }
            seriesMap.get(row.key).values.set(timestamp, row.value);
          }
          const timestamps = [...timeSet].sort((left, right) => left - right);
          const dataSeries = [...seriesMap.entries()].map(([key, item], index) => {
            let previousValue = null;
            const values = timestamps.map((timestamp) => {
              if (item.values.has(timestamp)) previousValue = item.values.get(timestamp);
              return previousValue;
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
          sheet.columns = [
            { header: copy.time, key: "timestamp", width: 22 },
            ...dataSeries.map((item, index) => ({
              header: item.header,
              key: `series${index + 1}`,
              width: 22,
            })),
          ];
          sheet.addRows(timestamps.map((timestamp, rowIndex) => {
            const row = { timestamp: new Date(timestamp) };
            dataSeries.forEach((item, index) => {
              row[`series${index + 1}`] = item.values[rowIndex];
            });
            return row;
          }));
          chartSpecs.push({
            group,
            sheetName: sheet.name,
            timestamps: timestamps.map((timestamp) => new Date(timestamp)),
            series: dataSeries,
          });
        }
        sheet.getColumn(1).numFmt = "yyyy-mm-dd hh:mm:ss";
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