"""
Web Research Agent — gathers real-world asset intelligence from the internet.
Uses browser automation (Playwright) + web search APIs + LLM analysis.
Actually opens browsers to search for detailed product service information.
"""

import json
import time
import asyncio
from typing import Any, Dict, List, Optional
from pathlib import Path

import pandas as pd
import requests

try:
    from bs4 import BeautifulSoup
except ImportError:
    BeautifulSoup = None

try:
    from playwright.async_api import async_playwright
except ImportError:
    async_playwright = None

from utils.config import settings
from utils.helpers import load_json_cache, save_json_cache, cache_key, truncate
from utils.logger import get_logger

logger = get_logger(__name__)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36"
}

RESEARCH_FIELDS = [
    "expected_lifespan_years",
    "recommended_service_interval_days",
    "max_service_interval_days",
    "min_service_interval_days",
    "common_failures",
    "warranty_details",
    "reliability_score",
    "spare_parts_availability",
    "manufacturer_maintenance_cycle",
    "resale_value_percentage",
    "service_cost_estimates",
    "maintenance_checklist",
]


class WebResearchAgent:
    """
    For each unique asset (brand + model combination), searches the web
    and uses LLM to structure the findings into a consistent schema.
    Results are cached to avoid repeated API calls.
    """

    def __init__(self):
        self.cache_path = settings.RESEARCH_CACHE
        self.cache: Dict = load_json_cache(self.cache_path)
        self._llm = None  # lazy-loaded

    @property
    def llm(self):
        """Lazy-load LLM client."""
        if self._llm is None:
            self._llm = self._build_llm()
        return self._llm

    def _build_llm(self):
        if settings.using_gemini:
            from langchain_google_genai import ChatGoogleGenerativeAI
            return ChatGoogleGenerativeAI(
                model=settings.LLM_MODEL,
                temperature=0.1,
                google_api_key=settings.GEMINI_API_KEY,
                max_output_tokens=1024,
            )
        elif settings.using_ollama:
            from langchain_community.llms import Ollama
            return Ollama(
                model=settings.OLLAMA_MODEL,
                base_url=settings.OLLAMA_BASE_URL,
                temperature=0.1,
            )
        else:
            logger.warning("No Gemini or Ollama key configured. WebResearchAgent will use fallbacks.")
            return None

    # ── Browser Automation Methods ────────────────────────────────────────────

    async def _browser_search_product_info(self, brand: str, model: str) -> Dict[str, Any]:
        """
        Actually opens a browser and searches for detailed product service information.
        """
        if not async_playwright:
            logger.warning("Playwright not installed. Using API search fallback.")
            return await self._api_search_product_info(brand, model)

        search_query = f'"{brand} {model}" service intervals maintenance schedule max min service times warranty'
        logger.info(f"Browser search: {search_query}")

        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=True)
                context = await browser.new_context(
                    user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
                )
                page = await context.new_page()

                # Search on Google
                await page.goto(f"https://www.google.com/search?q={search_query}&num=10")
                await page.wait_for_timeout(2000)

                # Extract search results
                search_results = []
                results = page.locator("div.g, div[data-ved]")
                count = await results.count()

                for i in range(min(count, 5)):  # Top 5 results
                    try:
                        result = results.nth(i)
                        title_elem = result.locator("h3").first
                        link_elem = result.locator("a").first
                        snippet_elem = result.locator("span[data-ved], div[data-ved] span").first

                        title = await title_elem.text_content() if await title_elem.is_visible() else ""
                        link = await link_elem.get_attribute("href") if await link_elem.is_visible() else ""
                        snippet = await snippet_elem.text_content() if await snippet_elem.is_visible() else ""

                        if title and link:
                            search_results.append({
                                "title": title.strip(),
                                "link": link,
                                "snippet": snippet.strip() if snippet else ""
                            })
                    except Exception as e:
                        logger.debug(f"Error extracting search result {i}: {e}")
                        continue

                # Visit top manufacturer/manuals sites
                detailed_info = {}
                manufacturer_sites = [
                    "support", "manuals", "service", "warranty", "maintenance"
                ]

                for result in search_results[:3]:  # Check top 3 results
                    if any(site in result["link"].lower() for site in manufacturer_sites):
                        try:
                            await page.goto(result["link"])
                            await page.wait_for_timeout(3000)

                            # Extract text content
                            content = await page.locator("body").text_content()
                            content = content[:10000]  # Limit content size

                            # Look for service interval information
                            service_info = self._extract_service_info_from_text(content)
                            if service_info:
                                detailed_info.update(service_info)

                        except Exception as e:
                            logger.debug(f"Error visiting {result['link']}: {e}")
                            continue

                await browser.close()

                # Structure the findings
                structured_data = await self._structure_browser_findings(
                    brand, model, search_results, detailed_info
                )

                return structured_data

        except Exception as e:
            logger.error(f"Browser search failed: {e}")
            return await self._api_search_product_info(brand, model)

    async def _api_search_product_info(self, brand: str, model: str) -> Dict[str, Any]:
        """
        Fallback API-based search when browser automation fails.
        """
        query = f"{brand} {model} service intervals maintenance schedule"
        search_text = self._search_duckduckgo(query)
        asset_info = {"brand": brand, "model": model, "category": "Unknown"}
        return self._llm_structure(f"{brand} {model}", asset_info, search_text)

    def _search_duckduckgo(self, query: str) -> str:
        """Perform DuckDuckGo search and scrape top result snippets."""
        try:
            url = f"https://html.duckduckgo.com/html/?q={requests.utils.quote(query + ' maintenance lifespan reliability')}"
            resp = requests.get(url, headers=HEADERS, timeout=10)
            resp.raise_for_status()
            if BeautifulSoup is None:
                logger.warning("bs4 is not installed; returning raw search content placeholder.")
                return f"Search completed for {query}, but HTML parsing is unavailable."
            soup = BeautifulSoup(resp.text, "html.parser")
            snippets = []
            for result in soup.find_all("a", {"class": "result__snippet"})[:5]:
                snippets.append(result.get_text(strip=True))
            text = " | ".join(snippets)
            logger.debug(f"Search result for '{query}': {truncate(text, 300)}")
            return text if text else f"No search results found for {query}"
        except Exception as e:
            logger.warning(f"DuckDuckGo search failed: {e}")
            return f"Search failed for {query}. Using LLM knowledge."

    def _extract_service_info_from_text(self, text: str) -> Dict[str, Any]:
        """
        Extract service interval information from webpage text.
        """
        import re

        service_info = {}

        # Look for service intervals
        interval_patterns = [
            r'service.*every\s*(\d+)\s*(day|week|month|year)s?',
            r'maintenance.*every\s*(\d+)\s*(day|week|month|year)s?',
            r'inspection.*every\s*(\d+)\s*(day|week|month|year)s?',
            r'check.*every\s*(\d+)\s*(day|week|month|year)s?',
        ]

        for pattern in interval_patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            if matches:
                for match in matches:
                    num, unit = match
                    days = self._convert_to_days(int(num), unit.lower())
                    if 'recommended_service_interval_days' not in service_info:
                        service_info['recommended_service_interval_days'] = days
                    elif days < service_info.get('min_service_interval_days', float('inf')):
                        service_info['min_service_interval_days'] = days
                    elif days > service_info.get('max_service_interval_days', 0):
                        service_info['max_service_interval_days'] = days

        # Look for warranty information
        warranty_patterns = [
            r'warranty.*(\d+)\s*(year|month)s?',
            r'coverage.*(\d+)\s*(year|month)s?',
        ]

        for pattern in warranty_patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            if matches:
                for match in matches:
                    num, unit = match
                    if unit.lower() in ['year', 'years']:
                        service_info['warranty_years'] = int(num)

        return service_info

    def _convert_to_days(self, num: int, unit: str) -> int:
        """Convert time units to days."""
        conversions = {
            'day': 1,
            'week': 7,
            'month': 30,
            'year': 365
        }
        return num * conversions.get(unit, 1)

    async def _browser_research_individual_asset(self, asset_id: str, asset_name: str,
                                               brand: str, model: str, category: str,
                                               asset_row: pd.Series) -> Dict[str, Any]:
        """
        Research an individual asset by opening browsers and searching for specific service information.
        Focuses on maintenance schedules, service intervals, and timing.
        """
        if not async_playwright:
            logger.warning("Playwright not installed. Using API search fallback.")
            return await self._api_research_individual_asset(asset_id, brand, model, category)

        # Create specific search queries for this asset
        search_queries = [
            f'"{brand} {model}" service interval days maintenance schedule',
            f'"{brand} {model}" how often service maintenance required',
            f'"{brand} {model}" recommended service frequency days',
            f'"{brand} {model}" maintenance schedule calendar',
            f'"{brand} {model}" service intervals timing',
        ]

        all_findings = {
            'asset_id': asset_id,
            'asset_name': asset_name,
            'brand': brand,
            'model': model,
            'category': category,
            'service_intervals_found': [],
            'maintenance_schedules': [],
            'recommended_service_days': [],
            'warranty_info': {},
            'manufacturer_guidelines': [],
            'reliability_data': {},
            'research_timestamp': datetime.now().isoformat(),
        }

        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=True)
                context = await browser.new_context(
                    user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
                )

                for query in search_queries[:2]:  # Limit to 2 queries per asset to be respectful
                    logger.info(f"Searching for asset {asset_id}: {query}")

                    page = await context.new_page()

                    # Search Google
                    await page.goto(f"https://www.google.com/search?q={query}&num=10")
                    await page.wait_for_timeout(3000)

                    # Extract search results
                    search_results = await self._extract_google_results(page)

                    # Visit top relevant pages
                    manufacturer_sites = await self._find_manufacturer_sites(search_results, brand)

                    for site_url in manufacturer_sites[:2]:  # Visit top 2 manufacturer sites
                        try:
                            await page.goto(site_url)
                            await page.wait_for_timeout(4000)

                            # Extract service information
                            service_data = await self._extract_service_information(page, brand, model)
                            if service_data:
                                all_findings['service_intervals_found'].extend(service_data.get('intervals', []))
                                all_findings['maintenance_schedules'].extend(service_data.get('schedules', []))
                                all_findings['recommended_service_days'].extend(service_data.get('days', []))
                                if service_data.get('warranty'):
                                    all_findings['warranty_info'].update(service_data['warranty'])

                        except Exception as e:
                            logger.debug(f"Error visiting {site_url}: {e}")

                    await page.close()

                await browser.close()

                # Process and structure all findings
                structured_data = await self._structure_individual_asset_findings(all_findings, asset_row)

                return structured_data

        except Exception as e:
            logger.error(f"Browser research failed for asset {asset_id}: {e}")
            return await self._api_research_individual_asset(asset_id, brand, model, category)

    # ── Helper Methods for Individual Asset Research ───────────────────────────

    async def _extract_google_results(self, page) -> List[Dict]:
        """Extract Google search results."""
        results = []
        try:
            result_elements = page.locator("div.g, div[data-ved]")
            count = await result_elements.count()

            for i in range(min(count, 8)):  # Top 8 results
                try:
                    element = result_elements.nth(i)
                    title_elem = element.locator("h3").first
                    link_elem = element.locator("a").first
                    snippet_elem = element.locator("span[data-ved], div[data-ved] span").first

                    title = await title_elem.text_content() if await title_elem.is_visible() else ""
                    link = await link_elem.get_attribute("href") if await link_elem.is_visible() else ""
                    snippet = await snippet_elem.text_content() if await snippet_elem.is_visible() else ""

                    if title and link:
                        results.append({
                            "title": title.strip(),
                            "link": link,
                            "snippet": snippet.strip() if snippet else ""
                        })
                except Exception as e:
                    logger.debug(f"Error extracting result {i}: {e}")
                    continue
        except Exception as e:
            logger.error(f"Error extracting Google results: {e}")

        return results

    async def _find_manufacturer_sites(self, search_results: List[Dict], brand: str) -> List[str]:
        """Find manufacturer/official sites from search results."""
        manufacturer_sites = []
        brand_lower = brand.lower()

        for result in search_results:
            link = result.get("link", "").lower()
            title = result.get("title", "").lower()

            # Check if it's likely an official site
            if any(keyword in link or keyword in title for keyword in [
                brand_lower, "support", "manuals", "service", "warranty",
                "maintenance", "official", "manufacturer"
            ]):
                if result["link"].startswith("http"):
                    manufacturer_sites.append(result["link"])

        return manufacturer_sites[:3]  # Return top 3

    async def _extract_service_information(self, page, brand: str, model: str) -> Dict[str, Any]:
        """Extract service and maintenance information from a webpage."""
        service_data = {
            'intervals': [],
            'schedules': [],
            'days': [],
            'warranty': {}
        }

        try:
            # Get all text content
            content = await page.locator("body").text_content()
            content = content[:20000]  # Limit content size

            # Extract service intervals
            intervals = self._extract_service_intervals_from_text(content)
            service_data['intervals'] = intervals

            # Extract maintenance schedules
            schedules = self._extract_maintenance_schedules(content)
            service_data['schedules'] = schedules

            # Extract recommended service days
            days = self._extract_recommended_days(content)
            service_data['days'] = days

            # Extract warranty information
            warranty = self._extract_warranty_info(content)
            service_data['warranty'] = warranty

        except Exception as e:
            logger.debug(f"Error extracting service info: {e}")

        return service_data

    def _extract_service_intervals_from_text(self, text: str) -> List[str]:
        """Extract service interval information from text."""
        intervals = []
        import re

        # Patterns for service intervals
        patterns = [
            r'service.*every\s*(\d+)\s*(day|week|month|year)s?',
            r'maintenance.*every\s*(\d+)\s*(day|week|month|year)s?',
            r'inspection.*every\s*(\d+)\s*(day|week|month|year)s?',
            r'check.*every\s*(\d+)\s*(day|week|month|year)s?',
            r'service.*interval.*(\d+)\s*(day|week|month|year)s?',
        ]

        for pattern in patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            for match in matches:
                num, unit = match
                intervals.append(f"Every {num} {unit}s")

        return list(set(intervals))  # Remove duplicates

    def _extract_maintenance_schedules(self, text: str) -> List[str]:
        """Extract maintenance schedule information."""
        schedules = []
        import re

        # Look for schedule-related text
        schedule_patterns = [
            r'maintenance.*schedule',
            r'service.*schedule',
            r'recommended.*maintenance',
            r'periodic.*maintenance',
        ]

        for pattern in schedule_patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            schedules.extend(matches)

        return list(set(schedules))

    def _extract_recommended_days(self, text: str) -> List[int]:
        """Extract recommended service days."""
        days = []
        import re

        # Look for day numbers in service contexts
        day_patterns = [
            r'service.*every\s*(\d+)\s*days?',
            r'maintenance.*every\s*(\d+)\s*days?',
            r'check.*every\s*(\d+)\s*days?',
            r'inspect.*every\s*(\d+)\s*days?',
        ]

        for pattern in day_patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            for match in matches:
                try:
                    days.append(int(match))
                except ValueError:
                    continue

        return list(set(days))

    def _extract_warranty_info(self, text: str) -> Dict[str, Any]:
        """Extract warranty information."""
        warranty = {}
        import re

        # Warranty patterns
        warranty_patterns = [
            r'warranty.*(\d+)\s*(year|month)s?',
            r'coverage.*(\d+)\s*(year|month)s?',
            r'warranted.*(\d+)\s*(year|month)s?',
        ]

        for pattern in warranty_patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            if matches:
                for match in matches:
                    num, unit = match
                    if unit.lower() in ['year', 'years']:
                        warranty['years'] = int(num)
                    elif unit.lower() in ['month', 'months']:
                        warranty['months'] = int(num)

        return warranty

    async def _structure_individual_asset_findings(self, findings: Dict, asset_row: pd.Series) -> Dict[str, Any]:
        """Structure individual asset findings using LLM."""
        if not self.llm:
            return findings

        prompt = f"""
        Analyze the browser research findings for this specific asset and structure the information.

        Asset Details:
        - ID: {findings['asset_id']}
        - Name: {findings['asset_name']}
        - Brand: {findings['brand']}
        - Model: {findings['model']}
        - Category: {findings['category']}

        Browser Research Findings:
        - Service Intervals Found: {findings['service_intervals_found']}
        - Maintenance Schedules: {findings['maintenance_schedules']}
        - Recommended Service Days: {findings['recommended_service_days']}
        - Warranty Info: {findings['warranty_info']}

        Asset Current Data from Excel:
        - Purchase Date: {asset_row.get('purchase_date', 'Unknown')}
        - Last Service Date: {asset_row.get('last_service_date', 'Unknown')}
        - Current Status: {asset_row.get('status', 'Unknown')}

        Please provide a structured analysis:

        1. Recommended service interval in days (based on browser research)
        2. Next service due date (calculate from last service or purchase)
        3. Maintenance priority (High/Medium/Low)
        4. Warranty status (Active/Expired/Unknown)
        5. Service urgency level (1-10, where 10 is most urgent)
        6. Key maintenance requirements from research
        7. Days until next service is required

        Return as JSON.
        """

        try:
            response = await self.llm.ainvoke(prompt)
            structured = json.loads(response.content.strip())

            # Merge with original findings
            structured.update(findings)
            return structured

        except Exception as e:
            logger.error(f"LLM structuring failed for asset {findings['asset_id']}: {e}")
            return findings

    async def _api_research_individual_asset(self, asset_id: str, brand: str, model: str, category: str) -> Dict[str, Any]:
        """Fallback API research for individual assets."""
        query = f"{brand} {model} service intervals maintenance schedule days"
        search_text = self._search_duckduckgo(query)

        return {
            'asset_id': asset_id,
            'brand': brand,
            'model': model,
            'category': category,
            'service_intervals_found': self._extract_service_intervals_from_text(search_text),
            'recommended_service_days': self._extract_recommended_days(search_text),
            'warranty_info': self._extract_warranty_info(search_text),
            'research_method': 'api_fallback',
            'research_timestamp': datetime.now().isoformat(),
        }

    def _default_asset_research(self, asset_id: str, brand: str, model: str, category: str) -> Dict[str, Any]:
        """Default research data when all methods fail."""
        return {
            'asset_id': asset_id,
            'brand': brand,
            'model': model,
            'category': category,
            'recommended_service_interval_days': 180,  # 6 months default
            'service_intervals_found': ['Every 6 months (default)'],
            'recommended_service_days': [180],
            'warranty_info': {'status': 'Unknown'},
            'research_method': 'default',
            'research_timestamp': datetime.now().isoformat(),
        }

    # ── Public API ────────────────────────────────────────────────────────────

    def run(self, df) -> Dict[str, Any]:
        """
        Research each INDIVIDUAL asset in the DataFrame, not just unique combinations.
        Each asset gets its own browser research for personalized service information.

        Returns:
            dict mapping asset_id → detailed researched data dict
        """
        import pandas as pd

        if df is None or df.empty:
            return {}

        # Research EACH individual asset, not just unique brand+model combinations
        asset_research = {}
        logger.info(f"WebResearchAgent: Researching {len(df)} individual assets with browser automation")

        for idx, row in df.iterrows():
            asset_id = str(row.get('asset_id', f'asset_{idx}'))
            asset_name = str(row.get('asset_name', ''))
            brand = str(row.get('brand', ''))
            model = str(row.get('model', ''))
            category = str(row.get('category', ''))

            logger.info(f"Researching asset {asset_id}: {brand} {model} ({asset_name})")

            try:
                # Research this specific asset with browser automation
                research_data = asyncio.run(self._browser_research_individual_asset(
                    asset_id, asset_name, brand, model, category, row
                ))

                asset_research[asset_id] = research_data
                time.sleep(2.0)  # Longer delay between assets to be respectful

            except Exception as e:
                logger.warning(f"Research failed for asset {asset_id}: {e}")
                asset_research[asset_id] = self._default_asset_research(asset_id, brand, model, category)

        # Also maintain the old unique research for compatibility
        unique_assets = self._extract_unique_assets(df)
        unique_research = {}

        for asset_key, asset_info in unique_assets.items():
            ck = cache_key(asset_key)
            if ck in self.cache:
                logger.info(f"Cache hit for unique asset: {asset_key}")
                unique_research[asset_key] = self.cache[ck]
            else:
                # Use the first asset's research data for this brand+model
                first_asset_id = None
                for asset_id, research in asset_research.items():
                    if (str(research.get('brand', '')) == str(asset_info.get('brand', '')) and
                        str(research.get('model', '')) == str(asset_info.get('model', ''))):
                        first_asset_id = asset_id
                        break

                if first_asset_id:
                    unique_research[asset_key] = asset_research[first_asset_id]
                    self.cache[ck] = asset_research[first_asset_id]

        # Persist updated cache
        save_json_cache(self.cache_path, self.cache)

        logger.info(f"WebResearchAgent: completed research for {len(asset_research)} individual assets")

        # Return both individual and unique research
        return {
            'individual_assets': asset_research,
            'unique_products': unique_research
        }
        return results

    # ── Private Helpers ───────────────────────────────────────────────────────

    def _extract_unique_assets(self, df) -> Dict[str, Dict]:
        """Return dict of '{brand} {model}' → {category, brand, model}."""
        result = {}
        for _, row in df.drop_duplicates(subset=["brand", "model"]).iterrows():
            brand = str(row.get("brand", "Unknown"))
            model = str(row.get("model", "Unknown"))
            category = str(row.get("category", "Asset"))
            key = f"{brand} {model}".strip()
            result[key] = {"brand": brand, "model": model, "category": category}
        return result

    def _search(self, query: str) -> str:
        """Perform DuckDuckGo search and scrape top result snippets."""
        try:
            url = f"https://html.duckduckgo.com/html/?q={requests.utils.quote(query + ' maintenance lifespan reliability')}"
            resp = requests.get(url, headers=HEADERS, timeout=10)
            resp.raise_for_status()
            if BeautifulSoup is None:
                logger.warning("bs4 is not installed; returning raw search content placeholder.")
                return f"Search completed for {query}, but HTML parsing is unavailable."
            soup = BeautifulSoup(resp.text, "html.parser")
            snippets = []
            for result in soup.find_all("a", {"class": "result__snippet"})[:5]:
                snippets.append(result.get_text(strip=True))
            text = " | ".join(snippets)
            logger.debug(f"Search result for '{query}': {truncate(text, 300)}")
            return text if text else f"No search results found for {query}"
        except Exception as e:
            logger.warning(f"DuckDuckGo search failed: {e}")
            return f"Search failed for {query}. Using LLM knowledge."

    def _llm_structure(self, asset_key: str, asset_info: Dict, search_text: str) -> Dict:
        """Use LLM to extract structured data from raw search snippets."""
        try:
            from langchain.schema import HumanMessage, SystemMessage
        except ImportError:
            from langchain_core.messages import HumanMessage, SystemMessage

        system_prompt = """You are an enterprise asset management expert. 
        Extract factual asset intelligence from web search snippets.
        Return ONLY a valid JSON object with these exact keys:
        - expected_lifespan_years (number, e.g. 5)
        - recommended_service_interval_days (number, e.g. 180)
        - common_failures (list of strings)
        - warranty_details (string describing typical warranty)
        - reliability_score (number 1-10)
        - spare_parts_availability (string: "Excellent"/"Good"/"Limited"/"Poor")
        - manufacturer_maintenance_cycle (string)
        - resale_value_percentage (number 0-100, % of original value after 3 years)
        - research_confidence (string: "High"/"Medium"/"Low")
        
        Use realistic industry-standard values if web data is insufficient.
        Return ONLY the JSON, no markdown, no explanation."""

        user_msg = f"""Asset: {asset_key}
Category: {asset_info.get('category', 'Unknown')}
Web search snippets: {truncate(search_text, 800)}

Extract and return the structured JSON:"""

        try:
            response = self.llm.invoke([
                SystemMessage(content=system_prompt),
                HumanMessage(content=user_msg),
            ])
            content = response.content.strip()
            # Strip markdown code block if present
            if content.startswith("```"):
                content = content.split("```")[1]
                if content.startswith("json"):
                    content = content[4:]
            data = json.loads(content)
            data["asset_key"] = asset_key
            data["source"] = "web+llm"
            return data
        except json.JSONDecodeError as e:
            logger.warning(f"LLM JSON parse failed for {asset_key}: {e}")
            return self._default_research(asset_info)
        except Exception as e:
            logger.error(f"LLM call failed for {asset_key}: {e}")
            return self._default_research(asset_info)

    def _default_research(self, asset_info: Dict) -> Dict:
        """Return sensible defaults when research fails."""
        category = asset_info.get("category", "").lower()

        lifespan_map = {
            "laptop": 4, "desktop": 6, "server": 7, "printer": 5,
            "phone": 3, "tablet": 4, "monitor": 8, "switch": 10,
        }
        lifespan = next((v for k, v in lifespan_map.items() if k in category), 5)

        return {
            "expected_lifespan_years": lifespan,
            "recommended_service_interval_days": 180,
            "common_failures": ["Hardware wear", "Software issues", "Component failure"],
            "warranty_details": "Typically 1-3 years manufacturer warranty",
            "reliability_score": 6,
            "spare_parts_availability": "Good",
            "manufacturer_maintenance_cycle": "Annual service recommended",
            "resale_value_percentage": 30,
            "research_confidence": "Low",
            "asset_key": f"{asset_info.get('brand', '')} {asset_info.get('model', '')}".strip(),
            "source": "default",
        }


# ── LangGraph node function ───────────────────────────────────────────────────

def research_node(state: Dict[str, Any]) -> Dict[str, Any]:
    """LangGraph node: Research web data for all unique assets."""
    agent = WebResearchAgent()
    web_research = agent.run(state.get("cleaned_df"))

    return {
        **state,
        "web_research": web_research,
        "status": "research_complete",
    }
