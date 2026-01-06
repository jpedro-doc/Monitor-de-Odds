"""
Aviator Data Monitor - Sistema de Extração e Monitoramento de Odds
Versão: 2.2.0 (Correção de Case-Sensitivity)
"""

import asyncio
import csv
import json
import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Set

from playwright.async_api import async_playwright, Page, Response

# AJUSTE FINAL DE IMPORTAÇÃO
try:
    # O erro indicou que o atributo correto é 'Stealth' (com S maiúsculo)
    from playwright_stealth.stealth import Stealth as apply_stealth
except ImportError:
    try:
        from playwright_stealth import stealth as apply_stealth
    except Exception:
        # Fallback para evitar que o código pare se o stealth falhar
        def apply_stealth(page):
            pass

# Configuração de Logging
logging.basicConfig(
    level=logging.INFO,
    format='[%(asctime)s] %(levelname)s - %(message)s',
    datefmt='%H:%M:%S'
)
logger = logging.getLogger(__name__)


class AviatorMonitor:
    def __init__(
            self,
            csv_file: str = "historico_aviator.csv",
            update_interval: int = 45,
            timezone: str = "America/Fortaleza"
    ):
        self.csv_file = Path(csv_file)
        self.update_interval = update_interval
        self.timezone = timezone
        self.processed_ids: Set[str] = set()
        self.user_agent = (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/130.0.0.0 Safari/537.36"
        )
        self._initialize_csv()
        self._load_processed_ids()

    def _initialize_csv(self) -> None:
        if not self.csv_file.exists():
            with open(self.csv_file, 'w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerow(['timestamp', 'data_hora_captura', 'odd', 'round_id', 'data_rodada'])
            logger.info(f"✓ Arquivo CSV criado: {self.csv_file}")

    def _load_processed_ids(self) -> None:
        if self.csv_file.exists():
            try:
                with open(self.csv_file, 'r', encoding='utf-8') as f:
                    reader = csv.DictReader(f)
                    for row in reader:
                        if 'round_id' in row:
                            self.processed_ids.add(row['round_id'])
                logger.info(f"✓ {len(self.processed_ids)} registros carregados")
            except Exception as e:
                logger.warning(f"⚠ Erro ao ler CSV: {e}")

    def _get_dynamic_url(self) -> str:
        current_date = datetime.now().strftime('%Y-%m-%d')
        base_url = "https://www.tipminer.com/api/v3/divisors-per-day/aviator"
        game_id = "019ab5c3-8495-7372-ba3b-ba2b55d8927e"
        return f"{base_url}/{game_id}/{current_date}?timezone={self.timezone}"

    async def _handle_response(self, response: Response) -> None:
        try:
            if 'divisors-per-day' in response.url and response.ok:
                json_data = await response.json()

                # Suporte a diferentes estruturas de JSON (TipMiner v3)
                odds_list = []
                if isinstance(json_data, list):
                    odds_list = json_data
                elif isinstance(json_data, dict):
                    odds_list = json_data.get('data') or json_data.get('divisors') or []

                new_count = 0
                for item in odds_list:
                    val = item.get('odd') or item.get('multiplier') or item.get('result')
                    ts = item.get('timestamp') or item.get('created_at') or item.get('time')

                    if val is None: continue

                    round_id = f"{ts}_{val}"

                    if round_id not in self.processed_ids:
                        with open(self.csv_file, 'a', newline='', encoding='utf-8') as f:
                            csv.writer(f).writerow([
                                ts,
                                datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                                val,
                                round_id,
                                datetime.now().strftime('%Y-%m-%d')
                            ])
                        self.processed_ids.add(round_id)
                        new_count += 1
                        logger.info(f"🎯 NOVA ODD: {val}x")

                if new_count > 0:
                    logger.info(f"✓ {new_count} novas odds salvas.")
        except Exception:
            pass

    async def _setup_page(self, page: Page) -> None:
        try:
            # Aplica o stealth (seja Stealth ou stealth conforme importado)
            apply_stealth(page)
        except Exception as e:
            logger.debug(f"Aviso Stealth: {e}")

        await page.set_extra_http_headers({
            'User-Agent': self.user_agent,
            'Accept-Language': 'pt-BR,pt;q=0.9',
            'Referer': 'https://www.tipminer.com/'
        })
        page.on('response', lambda res: asyncio.create_task(self._handle_response(res)))

    async def start_monitoring(self) -> None:
        logger.info("=" * 50)
        logger.info("🚀 MONITOR AVIATOR INICIADO")
        logger.info("=" * 50)

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=False)
            context = await browser.new_context()
            page = await context.new_page()

            await self._setup_page(page)

            while True:
                try:
                    url = self._get_dynamic_url()
                    logger.info(f"🔄 Sincronizando: {datetime.now().strftime('%H:%M:%S')}")

                    # Acessa a URL da API
                    await page.goto(url, wait_until='networkidle', timeout=60000)

                    await asyncio.sleep(self.update_interval)
                except Exception as e:
                    logger.error(f"⚠ Erro no ciclo: {e}")
                    await asyncio.sleep(20)


if __name__ == "__main__":
    monitor = AviatorMonitor()
    try:
        asyncio.run(monitor.start_monitoring())
    except KeyboardInterrupt:
        logger.info("🛑 Encerrado pelo usuário.")
        sys.exit(0)