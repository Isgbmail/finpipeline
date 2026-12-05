import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { App } from './app';

describe('App', () => {
  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [App],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();
  });

  afterEach(() => {
    TestBed.inject(HttpTestingController).verify();
  });

  it('loads market data into the analysis workspace', async () => {
    const fixture = TestBed.createComponent(App);
    fixture.detectChanges();
    const request = TestBed.inject(HttpTestingController).expectOne((req) =>
      req.url === '/api/prices'
        && req.params.get('days') === '30'
        && req.params.get('limit') === '5000',
    );
    const now = new Date();
    const recent = now.toISOString();
    const earlier = new Date(now.getTime() - 60_000).toISOString();
    const row = (minute_ts: string, close_price: number) => ({
      symbol: 'AAPL',
      minute_ts,
      n_ticks: 4,
      avg_price: close_price,
      min_price: close_price - 1,
      max_price: close_price + 1,
      open_price: close_price,
      close_price,
      minutes_since_prev: 1,
      pct_change_vs_prev_minute: 0.1,
    });
    request.flush({
      rows: [row(earlier, 100), row(recent, 101)],
      returned: 2,
      symbols: ['AAPL'],
    });
    await fixture.whenStable();
    fixture.detectChanges();

    expect(fixture.nativeElement.textContent).toContain('Performance comparée');
    expect(fixture.nativeElement.textContent).toContain('Indicateurs par actif');
    expect(fixture.nativeElement.textContent).toContain('Historique des observations');
    expect(fixture.nativeElement.textContent).toContain('AAPL');
  });
});
