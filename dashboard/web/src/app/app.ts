import { DatePipe, DecimalPipe } from '@angular/common';
import { HttpClient, HttpParams } from '@angular/common/http';
import { Component, computed, inject, signal } from '@angular/core';
import { firstValueFrom } from 'rxjs';

interface PriceRow {
  symbol: string;
  minute_ts: string;
  n_ticks: number;
  avg_price: number;
  min_price: number;
  max_price: number;
  open_price: number;
  close_price: number;
  minutes_since_prev: number | null;
  pct_change_vs_prev_minute: number | null;
}

interface PricesResponse {
  rows: PriceRow[];
  returned: number;
  symbols: string[];
}

type SortKey = keyof PriceRow;

function dateOffset(daysAgo: number): string {
  const date = new Date();
  date.setUTCDate(date.getUTCDate() - daysAgo);
  return date.toISOString().slice(0, 10);
}

@Component({
  selector: 'app-root',
  imports: [DatePipe, DecimalPipe],
  templateUrl: './app.html',
  styleUrl: './app.scss',
})
export class App {
  private readonly http = inject(HttpClient);

  protected readonly rows = signal<PriceRow[]>([]);
  protected readonly availableSymbols = signal<string[]>([]);
  protected readonly selectedSymbols = signal<string[] | null>(null);
  protected readonly loading = signal(false);
  protected readonly error = signal('');
  protected readonly search = signal('');
  protected readonly dataStartDate = dateOffset(29);
  protected readonly dataEndDate = dateOffset(0);
  protected readonly startDate = signal(dateOffset(29));
  protected readonly endDate = signal(dateOffset(0));
  protected readonly zoomPercent = signal(100);
  protected readonly showMovingAverage = signal(false);
  protected readonly lastUpdated = signal<Date | null>(null);
  protected readonly sortKey = signal<SortKey>('minute_ts');
  protected readonly sortDirection = signal<-1 | 1>(-1);
  protected readonly page = signal(0);
  protected readonly pageSize = signal(25);
  protected readonly hoverTime = signal<number | null>(null);

  protected readonly activeSymbols = computed(
    () => this.selectedSymbols() ?? this.availableSymbols(),
  );
  protected readonly dateRangeValid = computed(() => {
    const start = Date.parse(`${this.startDate()}T00:00:00Z`);
    const end = Date.parse(`${this.endDate()}T23:59:59Z`);
    return Number.isFinite(start) && Number.isFinite(end) && start <= end
      && end - start <= 30 * 24 * 60 * 60 * 1000;
  });
  protected readonly periodDays = computed(() => {
    const start = Date.parse(`${this.startDate()}T00:00:00Z`);
    const end = Date.parse(`${this.endDate()}T00:00:00Z`);
    return Number.isFinite(start) && Number.isFinite(end)
      ? Math.round((end - start) / (24 * 60 * 60 * 1000)) + 1
      : 0;
  });
  protected readonly filteredRows = computed(() => {
    if (!this.dateRangeValid()) return [];
    const start = Date.parse(`${this.startDate()}T00:00:00Z`);
    const end = Date.parse(`${this.endDate()}T23:59:59Z`);
    const symbols = new Set(this.activeSymbols());
    const query = this.search().trim().toLowerCase();
    return this.rows().filter((row) => {
      const timestamp = Date.parse(row.minute_ts);
      return symbols.has(row.symbol)
        && timestamp >= start
        && timestamp <= end
        && (!query || row.symbol.toLowerCase().includes(query));
    });
  });
  protected readonly sortedRows = computed(() => {
    const key = this.sortKey();
    const direction = this.sortDirection();
    return this.filteredRows().slice().sort((a, b) => {
      const left = a[key];
      const right = b[key];
      const comparison = typeof left === 'number' && typeof right === 'number'
        ? left - right
        : String(left ?? '').localeCompare(String(right ?? ''));
      return comparison * direction;
    });
  });
  protected readonly pageRows = computed(() => {
    const start = this.page() * this.pageSize();
    return this.sortedRows().slice(start, start + this.pageSize());
  });
  protected readonly pageCount = computed(
    () => Math.max(1, Math.ceil(this.sortedRows().length / this.pageSize())),
  );
  protected readonly chartRows = computed(() => {
    const rows = this.filteredRows();
    const count = Math.max(2, Math.ceil(rows.length * this.zoomPercent() / 100));
    return rows.slice(-count);
  });
  protected readonly groupedRows = computed(() => {
    const groups = new Map<string, PriceRow[]>();
    for (const row of this.filteredRows()) {
      const group = groups.get(row.symbol) ?? [];
      group.push(row);
      groups.set(row.symbol, group);
    }
    return [...groups.entries()].map(([symbol, rows]) => ({
      symbol,
      rows: rows.slice().sort((a, b) => a.minute_ts.localeCompare(b.minute_ts)),
    }));
  });
  protected readonly chartSeries = computed(() => {
    const groups = new Map<string, PriceRow[]>();
    for (const row of this.chartRows()) {
      const group = groups.get(row.symbol) ?? [];
      group.push(row);
      groups.set(row.symbol, group);
    }
    const relative = this.activeSymbols().length > 1;
    const series = [...groups.entries()].map(([symbol, rows], index) => {
      const orderedRows = rows.slice().sort((a, b) => a.minute_ts.localeCompare(b.minute_ts));
      const base = orderedRows[0]?.close_price ?? 1;
      const values = orderedRows.map((row) => relative ? row.close_price / base * 100 : row.close_price);
      const averages = values.map((_, pointIndex) => {
        const window = values.slice(Math.max(0, pointIndex - 19), pointIndex + 1);
        return window.length === 20
          ? window.reduce((sum, value) => sum + value, 0) / window.length
          : null;
      });
      return {
        symbol,
        color: ['#35e0bd', '#f4a261', '#60a5fa', '#f472b6'][index % 4],
        points: orderedRows.map((row, i) => ({
          timestamp: Date.parse(row.minute_ts),
          value: values[i],
          average: averages[i],
        })),
      };
    });
    const allPoints = series.flatMap((item) => item.points);
    if (!allPoints.length) return [];
    const allValues = allPoints.flatMap((point) =>
      point.average === null ? [point.value] : [point.value, point.average],
    );
    const timestamps = allPoints.map((point) => point.timestamp);
    const min = Math.min(...allValues);
    const range = Math.max(...allValues) - min || 1;
    const minTimestamp = Math.min(...timestamps);
    const timeRange = Math.max(...timestamps) - minTimestamp || 1;
    const toPath = (points: Array<{ timestamp: number; value: number | null }>) =>
      points.filter((point): point is { timestamp: number; value: number } => point.value !== null)
        .map((point) => {
          const x = ((point.timestamp - minTimestamp) / timeRange) * 900;
          const y = 220 - ((point.value - min) / range) * 200;
          return `${x.toFixed(1)},${y.toFixed(1)}`;
        }).join(' ');
    return series.map((item) => ({
      symbol: item.symbol,
      color: item.color,
      points: toPath(item.points.map(({ timestamp, value }) => ({ timestamp, value }))),
      averagePoints: toPath(item.points.map(({ timestamp, average }) => ({ timestamp, value: average }))),
    }));
  });
  protected readonly selectedStats = computed(() => this.groupedRows().map(({ symbol, rows }) => {
    const closes = rows.map((row) => row.close_price);
    const first = closes[0] ?? 0;
    const last = closes.at(-1) ?? 0;
    const returns = closes.slice(1).flatMap((price, index) => {
      const previous = closes[index];
      return previous ? [(price / previous - 1) * 100] : [];
    });
    const mean = returns.length
      ? returns.reduce((sum, value) => sum + value, 0) / returns.length
      : 0;
    const volatility = returns.length
      ? Math.sqrt(returns.reduce((sum, value) => sum + (value - mean) ** 2, 0) / returns.length)
      : 0;
    const lastWindow = closes.slice(-20);
    const movingAverage = lastWindow.length
      ? lastWindow.reduce((sum, value) => sum + value, 0) / lastWindow.length
      : null;
    return {
      symbol,
      latest: last || null,
      change: first && last ? (last / first - 1) * 100 : null,
      volatility,
      movingAverage,
      observations: rows.length,
    };
  }));
  protected readonly latestPrice = computed(() => {
    const stats = this.selectedStats();
    return stats.length === 1 ? stats[0].latest : null;
  });
  protected readonly periodChange = computed(() => {
    const changes = this.selectedStats().flatMap((stats) =>
      stats.change === null ? [] : [stats.change],
    );
    return changes.length
      ? changes.reduce((sum, value) => sum + value, 0) / changes.length
      : null;
  });
  protected readonly averageVolatility = computed(() => {
    const values = this.selectedStats().map((stats) => stats.volatility);
    return values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : null;
  });
  protected readonly averageMovingAverage = computed(() => {
    const values = this.selectedStats().flatMap((stats) =>
      stats.movingAverage === null ? [] : [stats.movingAverage],
    );
    return values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : null;
  });
  protected readonly latestObservation = computed(
    () => this.filteredRows().at(-1)?.minute_ts ?? null,
  );
  protected readonly hoverX = computed(() => {
    const timestamp = this.hoverTime();
    const rows = this.chartRows();
    if (timestamp === null || rows.length < 2) return null;
    const first = Date.parse(rows[0].minute_ts);
    const last = Date.parse(rows.at(-1)!.minute_ts);
    return ((timestamp - first) / (last - first || 1)) * 900;
  });
  protected readonly hoverRows = computed(() => {
    const timestamp = this.hoverTime();
    if (timestamp === null) return [];
    const nearest = new Map<string, PriceRow>();
    for (const row of this.chartRows()) {
      const current = nearest.get(row.symbol);
      if (!current || Math.abs(Date.parse(row.minute_ts) - timestamp)
        < Math.abs(Date.parse(current.minute_ts) - timestamp)) {
        nearest.set(row.symbol, row);
      }
    }
    return [...nearest.values()];
  });

  constructor() {
    void this.refresh();
  }

  protected async refresh(): Promise<void> {
    this.loading.set(true);
    this.error.set('');
    const params = new HttpParams().set('days', 30).set('limit', 5000);
    try {
      const response = await firstValueFrom(
        this.http.get<PricesResponse>('/api/prices', { params }),
      );
      this.rows.set(response.rows);
      this.availableSymbols.set(response.symbols);
      this.lastUpdated.set(new Date());
      this.page.set(0);
    } catch {
      this.error.set('Impossible de charger les données. Vérifiez PostgreSQL et réessayez.');
    } finally {
      this.loading.set(false);
    }
  }

  protected toggleSymbol(symbol: string, event: Event): void {
    const checked = (event.target as HTMLInputElement).checked;
    const current = this.selectedSymbols() ?? [...this.availableSymbols()];
    const updated = checked
      ? [...new Set([...current, symbol])]
      : current.filter((item) => item !== symbol);
    this.selectedSymbols.set(updated.length === this.availableSymbols().length ? null : updated);
    this.page.set(0);
  }

  protected selectAllSymbols(): void {
    this.selectedSymbols.set(null);
    this.page.set(0);
  }

  protected isSymbolSelected(symbol: string): boolean {
    return this.activeSymbols().includes(symbol);
  }

  protected onStartDateChange(event: Event): void {
    this.startDate.set((event.target as HTMLInputElement).value);
    this.page.set(0);
  }

  protected onEndDateChange(event: Event): void {
    this.endDate.set((event.target as HTMLInputElement).value);
    this.page.set(0);
  }

  protected setPeriod(days: number): void {
    this.endDate.set(dateOffset(0));
    this.startDate.set(dateOffset(days - 1));
    this.page.set(0);
  }

  protected onSearchChange(event: Event): void {
    this.search.set((event.target as HTMLInputElement).value);
    this.page.set(0);
  }

  protected onPageSizeChange(event: Event): void {
    this.pageSize.set(Number((event.target as HTMLSelectElement).value));
    this.page.set(0);
  }

  protected sortBy(key: SortKey): void {
    if (this.sortKey() === key) {
      this.sortDirection.set(this.sortDirection() === 1 ? -1 : 1);
    } else {
      this.sortKey.set(key);
      this.sortDirection.set(key === 'minute_ts' ? -1 : 1);
    }
  }

  protected onChartMove(event: PointerEvent): void {
    const svg = event.currentTarget as SVGSVGElement;
    const bounds = svg.getBoundingClientRect();
    if (bounds.width === 0) return;
    const ratio = Math.max(0, Math.min(1, (event.clientX - bounds.left) / bounds.width));
    const rows = this.chartRows();
    if (rows.length < 2) return;
    const first = Date.parse(rows[0].minute_ts);
    const last = Date.parse(rows.at(-1)!.minute_ts);
    this.hoverTime.set(first + ratio * (last - first));
  }

  protected clearChartHover(): void {
    this.hoverTime.set(null);
  }

  protected formatPrice(price: number | null): string {
    return price === null
      ? '—'
      : new Intl.NumberFormat('en-US', {
          style: 'currency',
          currency: 'USD',
          maximumFractionDigits: 2,
        }).format(price);
  }

  protected formatChange(change: number | null): string {
    return change === null ? '—' : `${change >= 0 ? '+' : ''}${change.toFixed(2)}%`;
  }

  protected formatTime(timestamp: string): string {
    return new Intl.DateTimeFormat('fr-FR', {
      dateStyle: 'medium',
      timeStyle: 'short',
      timeZone: 'UTC',
    }).format(new Date(timestamp));
  }

  protected downloadCsv(): void {
    const columns: SortKey[] = [
      'symbol',
      'minute_ts',
      'open_price',
      'close_price',
      'max_price',
      'min_price',
      'n_ticks',
      'pct_change_vs_prev_minute',
    ];
    const csvCell = (value: string | number | null): string => {
      const text = String(value ?? '');
      const safe = /^[\s]*[=+\-@]/.test(text) ? `'${text}` : text;
      return `"${safe.replaceAll('"', '""')}"`;
    };
    const csv = [
      columns.join(','),
      ...this.sortedRows().map((row) =>
        columns.map((column) => csvCell(row[column])).join(','),
      ),
    ].join('\r\n');
    this.download(csv, 'fin_pipeline_prices.csv', 'text/csv;charset=utf-8');
  }

  protected downloadReport(): void {
    const report = {
      generatedAt: new Date().toISOString(),
      period: { start: this.startDate(), end: this.endDate() },
      assets: this.selectedStats(),
      observations: this.sortedRows().length,
      rows: this.sortedRows(),
    };
    this.download(
      JSON.stringify(report, null, 2),
      'fin_pipeline_report.json',
      'application/json;charset=utf-8',
    );
  }

  private download(content: string, filename: string, type: string): void {
    const url = URL.createObjectURL(new Blob([content], { type }));
    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    link.click();
    URL.revokeObjectURL(url);
  }
}
