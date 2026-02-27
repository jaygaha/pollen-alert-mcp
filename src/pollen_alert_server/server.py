import logging
import os

import httpx
from mcp.server.models import InitializationOptions
import mcp.types as types
from mcp.server import NotificationOptions, Server
from pydantic import AnyUrl
import mcp.server.stdio

from dotenv import load_dotenv

from pollen_alert_server.api_response_model import AmbeePollenResponse, AmbeeAddressResponse

load_dotenv()

logger = logging.getLogger(__name__)

# Configuration & Constants
API_BASE_URL = "https://api.ambeedata.com"
API_KEY = os.getenv("API_KEY")

# Server setup
server = Server("pollen-alert-server")

"""
Resources
    - list_resources():
"""

@server.list_resources()
async def handle_list_resources() -> list[types.Resource]:
    return [
        types.Resource(
            uri=AnyUrl("pollen://mitigation-guide"),
            name="Hayfever Mitigation Guide",
            description="Tips and strategies for reducing allergy symptoms based on pollen levels.",
            mimeType="text/markdown",
        ),
        types.Resource(
            uri=AnyUrl("pollen://allergen-info"),
            name="Allergen Information",
            description="Information about different types of pollen and their peak seasons.",
            mimeType="text/markdown",
        )
    ]

@server.read_resource()
async def handle_read_resource(uri: str) -> str:
    if uri == "pollen://mitigation-guide":
        return """
# Hayfever Mitigation Strategies
1. **High Pollen Days**: Keep windows closed, use HEPA filters.
2. **Personal Care**: Shower and wash hair after being outdoors to remove trapped pollen.
3. **Timing**: Pollen counts are usually highest in the early morning and late evening.
4. **Gear**: Wear wraparound sunglasses to prevent pollen from entering eyes.
        """
    elif uri == "pollen://allergen-info":
        return """
# Common Allergens
- **Birch**: Early spring (March-May).
- **Grass**: Late spring to mid-summer (May-July).
- **Ragweed**: Late summer to autumn (August-October).
        """
    raise ValueError(f"Resource not found: {uri}")

"""
Tool
    - list_tools():
"""

@server.list_tools()
async def handle_list_tools() -> list[types.Tool]:
    return [
        types.Tool(
            name="get_pollen_forecast",
            description="Get pollen levels (tree, grass, weed) and species-level risk for a specific latitude and longitude.",
            inputSchema={
                "type": "object",
                "properties": {
                    "latitude": {"type": "number"},
                    "longitude": {"type": "number"},
                },
                "required": ["latitude", "longitude"],
            }
        ),
        types.Tool(
            name="get_coordinates",
            description="Convert a place name into latitude and longitude.",
            inputSchema={
                "type": "object",
                "properties": {
                    "place": {"type": "string"},
                },
                "required": ["place"],
            },
        ),
    ]

@server.call_tool()
async def handle_call_tool(name: str, arguments: dict | None) -> list[types.TextContent]:
    if not arguments:
        raise TypeError("No arguments provided")

    async with httpx.AsyncClient() as client:
        if name == "get_coordinates":
            place = arguments.get("place")
            try:
                response = await client.get(
                    f"{API_BASE_URL}/geocode/by-place",
                    params={"place": place},
                    headers={
                        "Content-type": "application/json",
                        "x-api-key": API_KEY,
                    },
                )
                response.raise_for_status()
            except httpx.HTTPStatusError as e:
                return [types.TextContent(type="text", text=f"API error fetching coordinates for '{place}': {e.response.status_code}")]
            except httpx.RequestError as e:
                return [types.TextContent(type="text", text=f"Network error fetching coordinates for '{place}': {e}")]

            data = response.json()
            if data.get("message") != "success" or not data.get("data"):
                return [types.TextContent(type="text", text=f"Could not find coordinates for '{place}'")]

            location_result = AmbeeAddressResponse.model_validate(data)
            first = location_result.data[0]
            lat, lng = first.lat, first.lng
            city = first.address.city
            country = first.address.countryName
            return [types.TextContent(type="text", text=f"Location: {place} — {city}, {country} (Lat: {lat}, Lon: {lng})")]

        elif name == "get_pollen_forecast":
            lat = arguments.get("latitude")
            lng = arguments.get("longitude")

            try:
                response = await client.get(
                    f"{API_BASE_URL}/latest/pollen/by-lat-lng",
                    params={"lat": lat, "lng": lng},
                    headers={
                        "Content-type": "application/json",
                        "x-api-key": API_KEY,
                    },
                )
                response.raise_for_status()
            except httpx.HTTPStatusError as e:
                return [types.TextContent(type="text", text=f"API error fetching pollen data: {e.response.status_code}")]
            except httpx.RequestError as e:
                return [types.TextContent(type="text", text=f"Network error fetching pollen data: {e}")]

            pollen_result = AmbeePollenResponse.model_validate(response.json())
            report = "Current Pollen Levels (grains/m³):\n"
            if pollen_result.data:
                latest = pollen_result.data[0]
                report += f"Timezone: {latest.timezone}\n"
                report += f"Updated: {latest.updatedAt}\n\n"

                report += "Pollen Counts:\n"
                for category, count in latest.Count.items():
                    report += f"  - {category}: {count}\n"

                report += "\nRisk Levels:\n"
                for category, risk in latest.Risk.items():
                    report += f"  - {category}: {risk}\n"

                if latest.Species:
                    report += "\nSpecies Risk:\n"
                    for field_name, value in latest.Species.model_dump(by_alias=True).items():
                        if value:
                            report += f"  - {field_name}: {value}\n"

                logger.debug("Risk in %s: %s", latest.timezone, latest.Risk)
            else:
                report += "No pollen data available for this location."

            return [types.TextContent(type="text", text=report)]

        raise ValueError(f"Tool not found: {name}")

"""
Prompt
"""

@server.list_prompts()
async def handle_list_prompts() -> list[types.Prompt]:
    return [
        types.Prompt(
            name="analyze_pollen_risk",
            description="Instructs the AI to analyze pollen data and provide medical-grade context.",
            arguments=[
                types.PromptArgument(
                    name="place",
                    description="The place name to analyze.",
                    required=True,
                )
            ],
        )
    ]

@server.get_prompt()
async def handle_get_prompt(name: str, arguments: dict[str, str] | None) -> types.GetPromptResult:
    if name == "analyze_pollen_risk":
        place = arguments.get("place") if arguments else "your location"
        return types.GetPromptResult(
            description="Pollen analysis prompt",
            messages=[
                types.PromptMessage(
                    role="user",
                    content=types.TextContent(
                        type="text",
                        text=f"Please check the pollen levels for {place}. First, find the coordinates, then fetch the forecast. Finally, cross-reference with the mitigation-guide resource and explain the risk to a hayfever patient."
                    ),
                )
            ],
        )
    raise ValueError(f"Prompt not found: {name}")

async def main():
    if not API_KEY:
        raise RuntimeError("API_KEY environment variable is not set. Create a .env file or export API_KEY.")

    async with mcp.server.stdio.stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream,
            write_stream,
            InitializationOptions(
                server_name="pollen-alert-mcp",
                server_version="0.1.0",
                capabilities=server.get_capabilities(
                    notification_options=NotificationOptions(),
                    experimental_capabilities={},
                ),
            ),
        )
