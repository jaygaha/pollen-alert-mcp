# Pollen Alert Notification System — n8n Automation Plan

This document describes the architecture for an automated pollen notification system built on **n8n** (workflow automation platform). The system periodically checks pollen levels via the Ambee API and sends alerts through multiple channels when thresholds are exceeded.

---

## Table of Contents

1. [Workflow Architecture Overview](#workflow-architecture-overview)
2. [ASCII Workflow Diagram](#ascii-workflow-diagram)
3. [Node-by-Node Breakdown](#node-by-node-breakdown)
4. [User Configuration Schema](#user-configuration-schema)
5. [State Tracking & Duplicate Prevention](#state-tracking--duplicate-prevention)
6. [Alert Logic](#alert-logic)
7. [Notification Templates](#notification-templates)
8. [n8n Setup Instructions](#n8n-setup-instructions)
9. [Future Enhancements](#future-enhancements)

---

## Workflow Architecture Overview

The system consists of two n8n workflows:

| Workflow | Trigger | Purpose |
|----------|---------|---------|
| **Pollen Check (Realtime)** | Cron (every 3 hours) | Fetch pollen data, evaluate thresholds, send immediate alerts |
| **Daily Summary** | Cron (08:00 local time) | Send a daily morning digest of pollen levels for all configured locations |

Both workflows share the same Ambee API integration and notification channel logic, but differ in trigger timing and message format.

---

## ASCII Workflow Diagram

### Realtime Alert Workflow

```
┌─────────────┐     ┌──────────────────┐     ┌──────────────────┐
│  Cron        │────▶│  Load Config     │────▶│  Loop: Locations │
│  (every 3h)  │     │  (Static/JSON)   │     │                  │
└─────────────┘     └──────────────────┘     └────────┬─────────┘
                                                       │
                                              ┌────────▼─────────┐
                                              │  HTTP Request     │
                                              │  Ambee Geocode    │
                                              │  (if no lat/lng)  │
                                              └────────┬─────────┘
                                                       │
                                              ┌────────▼─────────┐
                                              │  HTTP Request     │
                                              │  Ambee Pollen API │
                                              └────────┬─────────┘
                                                       │
                                              ┌────────▼─────────┐
                                              │  Function Node    │
                                              │  Evaluate         │
                                              │  Thresholds       │
                                              └────────┬─────────┘
                                                       │
                                              ┌────────▼─────────┐
                                              │  Function Node    │
                                              │  Check State      │
                                              │  (dedup alerts)   │
                                              └────────┬─────────┘
                                                       │
                                       ┌───────────────┼───────────────┐
                                       │               │               │
                              ┌────────▼──┐   ┌───────▼───┐   ┌──────▼───────┐
                              │  Email     │   │  Slack /   │   │  FCM Push    │
                              │  (SMTP)    │   │  LINE      │   │  Notification│
                              └───────────┘   └───────────┘   └──────────────┘
```

### Daily Summary Workflow

```
┌─────────────┐     ┌──────────────────┐     ┌──────────────────┐
│  Cron        │────▶│  Load Config     │────▶│  Loop: Locations │
│  (08:00)     │     │                  │     │                  │
└─────────────┘     └──────────────────┘     └────────┬─────────┘
                                                       │
                                              ┌────────▼─────────┐
                                              │  Fetch Pollen    │
                                              │  (all locations)  │
                                              └────────┬─────────┘
                                                       │
                                              ┌────────▼─────────┐
                                              │  Function Node    │
                                              │  Build Summary    │
                                              └────────┬─────────┘
                                                       │
                                       ┌───────────────┼───────────────┐
                                       │               │               │
                              ┌────────▼──┐   ┌───────▼───┐   ┌──────▼───────┐
                              │  Email     │   │  Slack /   │   │  FCM Push    │
                              │            │   │  LINE      │   │              │
                              └───────────┘   └───────────┘   └──────────────┘
```

---

## Node-by-Node Breakdown

### 1. Cron Trigger

| Property | Realtime | Daily Summary |
|----------|----------|---------------|
| Mode | Every X hours | At fixed time |
| Interval | 3 hours | 08:00 daily |

**n8n node type:** `n8n-nodes-base.cron`

### 2. Load Configuration (Set / Code Node)

Loads the user configuration (see [schema below](#user-configuration-schema)). In the simplest approach, the config is embedded directly in a **Set** node. For more flexibility, it can be loaded from:

- A local JSON file (via **Read Binary File** node)
- An environment variable
- A database or external API

**n8n node type:** `n8n-nodes-base.set` or `n8n-nodes-base.code`

### 3. Loop Over Locations (SplitInBatches)

Iterates over each configured location. For each location, the workflow fetches pollen data and evaluates thresholds.

**n8n node type:** `n8n-nodes-base.splitInBatches`

### 4. Geocode Request (HTTP Request) — Conditional

Only executed if the location config provides a `place` name instead of `lat`/`lng` coordinates.

```
GET https://api.ambeedata.com/geocode/by-place?place={{location.place}}
Headers:
  x-api-key: {{$env.AMBEE_API_KEY}}
  Content-type: application/json
```

**Response structure** (from Ambee API):
```json
{
  "message": "success",
  "data": [
    {
      "lat": 35.7356,
      "lng": 139.6522,
      "address": {
        "label": "Nerima, Tokyo, Japan",
        "city": "Nerima",
        "countryName": "Japan"
      }
    }
  ]
}
```

**n8n node type:** `n8n-nodes-base.httpRequest`

### 5. Pollen API Request (HTTP Request)

Fetches current pollen data for the resolved coordinates.

```
GET https://api.ambeedata.com/latest/pollen/by-lat-lng?lat={{lat}}&lng={{lng}}
Headers:
  x-api-key: {{$env.AMBEE_API_KEY}}
  Content-type: application/json
```

**Response structure** (from Ambee API):
```json
{
  "message": "success",
  "lat": 35.7356,
  "lng": 139.6522,
  "data": [
    {
      "Count": {
        "grass_pollen": 20,
        "tree_pollen": 145,
        "weed_pollen": 10
      },
      "Risk": {
        "grass_pollen": "Low",
        "tree_pollen": "High",
        "weed_pollen": "Low"
      },
      "Species": {
        "Birch": "Low",
        "Cypress": "High",
        "Grass / Poaceae": "Low",
        ...
      },
      "updatedAt": "2026-02-27T06:00:00.000Z",
      "timezone": "Asia/Tokyo"
    }
  ]
}
```

**n8n node type:** `n8n-nodes-base.httpRequest`

### 6. Threshold Evaluation (Code Node)

A JavaScript code node that compares pollen counts and risk levels against configured thresholds and produces a list of triggered alerts.

```javascript
const config = $input.first().json.config;
const pollenData = $input.first().json.pollenData;
const location = $input.first().json.location;

const alerts = [];
const count = pollenData.Count;
const risk = pollenData.Risk;
const thresholds = config.thresholds;

// Check count-based thresholds
for (const [category, value] of Object.entries(count)) {
  if (thresholds.count[category] && value >= thresholds.count[category]) {
    alerts.push({
      type: "count",
      category,
      value,
      threshold: thresholds.count[category],
      risk: risk[category],
    });
  }
}

// Check risk-level thresholds
const riskOrder = { Low: 1, Moderate: 2, High: 3, "Very High": 4 };
const minRisk = riskOrder[thresholds.min_risk_level] || 3;

for (const [category, level] of Object.entries(risk)) {
  if ((riskOrder[level] || 0) >= minRisk) {
    alerts.push({
      type: "risk",
      category,
      level,
      count: count[category],
    });
  }
}

return [{
  json: {
    location,
    pollenData,
    alerts,
    hasAlerts: alerts.length > 0,
    timestamp: new Date().toISOString(),
  }
}];
```

**n8n node type:** `n8n-nodes-base.code`

### 7. State Check / Deduplication (Code Node)

Prevents sending the same alert repeatedly. Uses n8n's **static data** (workflow-level persistent storage) to track the last alert state per location.

```javascript
const { location, alerts, timestamp } = $input.first().json;
const staticData = $getWorkflowStaticData("global");

const stateKey = `alert_${location.name}`;
const lastAlert = staticData[stateKey];

// Cooldown period: don't re-alert for the same risk level within 6 hours
const COOLDOWN_MS = 6 * 60 * 60 * 1000;

const newAlerts = alerts.filter(alert => {
  const alertKey = `${alert.category}_${alert.type}`;
  const lastSent = lastAlert?.[alertKey];
  if (!lastSent) return true;

  const elapsed = Date.now() - new Date(lastSent).getTime();
  return elapsed > COOLDOWN_MS;
});

// Update state with sent timestamps
if (newAlerts.length > 0) {
  if (!staticData[stateKey]) staticData[stateKey] = {};
  for (const alert of newAlerts) {
    const alertKey = `${alert.category}_${alert.type}`;
    staticData[stateKey][alertKey] = timestamp;
  }
}

return [{
  json: {
    ...($input.first().json),
    alerts: newAlerts,
    hasAlerts: newAlerts.length > 0,
    deduplicatedCount: alerts.length - newAlerts.length,
  }
}];
```

**n8n node type:** `n8n-nodes-base.code`

### 8. Notification Nodes

After the dedup check, alerts are routed to enabled notification channels using an **IF** node to gate on `hasAlerts === true`, followed by parallel notification sends.

See [Notification Templates](#notification-templates) for message formats.

---

## User Configuration Schema

A single JSON object defines all user preferences. This is embedded in the workflow or loaded from an external source.

```json
{
  "locations": [
    {
      "name": "Home — Nerima, Tokyo",
      "place": "Nerima, Tokyo",
      "lat": null,
      "lng": null,
      "note": "lat/lng are resolved automatically from place name if null"
    },
    {
      "name": "Office — Shibuya",
      "lat": 35.6580,
      "lng": 139.7016,
      "place": null,
      "note": "Direct coordinates skip the geocode step"
    }
  ],
  "thresholds": {
    "count": {
      "tree_pollen": 100,
      "grass_pollen": 50,
      "weed_pollen": 30
    },
    "min_risk_level": "High",
    "note": "min_risk_level triggers when any category reaches this level or above. Options: Low, Moderate, High, Very High"
  },
  "notifications": {
    "email": {
      "enabled": true,
      "to": "user@example.com",
      "from": "pollen-alert@example.com"
    },
    "slack": {
      "enabled": true,
      "webhook_url": "https://hooks.slack.com/services/T00/B00/xxxxx"
    },
    "line": {
      "enabled": false,
      "channel_access_token": "",
      "user_id": "",
      "note": "LINE Messaging API push message"
    },
    "fcm": {
      "enabled": false,
      "server_key": "",
      "device_token": "",
      "note": "Firebase Cloud Messaging for push notifications"
    }
  },
  "schedule": {
    "realtime_interval_hours": 3,
    "daily_summary_time": "08:00",
    "timezone": "Asia/Tokyo"
  },
  "alert_cooldown_hours": 6
}
```

### Configuration Field Reference

| Field | Type | Description |
|-------|------|-------------|
| `locations[].name` | string | Human-readable label for the location |
| `locations[].place` | string\|null | Place name (used for geocoding) |
| `locations[].lat` | number\|null | Latitude (if known; skips geocode) |
| `locations[].lng` | number\|null | Longitude (if known; skips geocode) |
| `thresholds.count.*` | number | Pollen count (grains/m³) that triggers an alert |
| `thresholds.min_risk_level` | string | Minimum risk level to trigger alert |
| `notifications.*.enabled` | boolean | Whether this channel is active |
| `schedule.realtime_interval_hours` | number | How often to check pollen levels |
| `schedule.daily_summary_time` | string | Time of day for morning summary |
| `schedule.timezone` | string | IANA timezone for scheduling |
| `alert_cooldown_hours` | number | Hours before re-alerting for the same condition |

---

## State Tracking & Duplicate Prevention

### Problem

Without state tracking, a 3-hour cron cycle will send the same "High tree pollen" alert 8 times per day if levels remain elevated.

### Solution

Use **n8n workflow static data** (`$getWorkflowStaticData("global")`) to persist alert state between executions.

**State structure:**
```json
{
  "alert_Home — Nerima, Tokyo": {
    "tree_pollen_risk": "2026-02-27T06:00:00.000Z",
    "tree_pollen_count": "2026-02-27T06:00:00.000Z"
  }
}
```

**Rules:**
1. When an alert fires, record `{category}_{type}: timestamp` in static data
2. On the next run, skip alerts where `now - lastSent < cooldown_hours`
3. If the risk level **increases** (e.g., High → Very High), send again regardless of cooldown
4. Daily summary always sends (no dedup) — it uses a separate workflow
5. Static data resets if the workflow is deactivated and reactivated (acceptable for this use case)

### Escalation Override

The dedup logic includes an escalation check:

```javascript
// Always re-alert if risk level increased
const previousRisk = staticData[stateKey]?.[`${category}_riskLevel`];
const currentRisk = riskOrder[level];
if (previousRisk && currentRisk > previousRisk) {
  return true; // bypass cooldown
}
```

---

## Alert Logic

### Realtime Mode

Triggered every N hours. For each location:

1. Fetch current pollen data from Ambee API
2. Evaluate **count thresholds** — fire if any pollen count exceeds the configured value
3. Evaluate **risk thresholds** — fire if any risk level meets or exceeds `min_risk_level`
4. Deduplicate against recent alerts (cooldown window)
5. Send to all enabled notification channels

### Daily Summary Mode

Triggered once per day at the configured time:

1. Fetch current pollen data for all locations
2. Build a combined summary (no threshold evaluation — always sends)
3. Include: all pollen counts, risk levels, and top species
4. Send to all enabled notification channels

### Decision Matrix

| Condition | Realtime Alert | Daily Summary |
|-----------|---------------|---------------|
| Tree pollen ≥ threshold | Yes | Included |
| Grass pollen ≥ threshold | Yes | Included |
| Weed pollen ≥ threshold | Yes | Included |
| Any risk ≥ min_risk_level | Yes | Included |
| All levels below threshold | No alert | Still sends (informational) |
| Same alert within cooldown | Suppressed | N/A (always sends) |
| Risk level escalation | Sends (bypasses cooldown) | Included |

---

## Notification Templates

### Email (SMTP)

**Subject:** `⚠️ Pollen Alert: {{location.name}}`

**Body (HTML):**
```html
<h2>Pollen Alert for {{location.name}}</h2>
<p>The following pollen levels have exceeded your configured thresholds:</p>

<table border="1" cellpadding="8" cellspacing="0">
  <tr>
    <th>Category</th>
    <th>Count (grains/m³)</th>
    <th>Risk Level</th>
    <th>Your Threshold</th>
  </tr>
  {{#each alerts}}
  <tr>
    <td>{{category}}</td>
    <td>{{value}}</td>
    <td>{{risk}}</td>
    <td>{{threshold}}</td>
  </tr>
  {{/each}}
</table>

<h3>Top Species</h3>
<ul>
  {{#each topSpecies}}
  <li>{{name}}: {{risk}}</li>
  {{/each}}
</ul>

<p><em>Updated: {{timestamp}} ({{timezone}})</em></p>
<p style="color: #888; font-size: 12px;">
  Powered by Pollen Alert MCP &bull; Ambee API
</p>
```

**Daily Summary Subject:** `🌿 Daily Pollen Summary — {{date}}`

**Daily Summary Body** includes a table of all locations with their current levels, no threshold comparison.

---

### Slack (Incoming Webhook)

**Realtime Alert Payload:**
```json
{
  "blocks": [
    {
      "type": "header",
      "text": {
        "type": "plain_text",
        "text": "⚠️ Pollen Alert: {{location.name}}"
      }
    },
    {
      "type": "section",
      "fields": [
        {
          "type": "mrkdwn",
          "text": "*🌳 Tree Pollen*\nCount: {{count.tree_pollen}} grains/m³\nRisk: {{risk.tree_pollen}}"
        },
        {
          "type": "mrkdwn",
          "text": "*🌾 Grass Pollen*\nCount: {{count.grass_pollen}} grains/m³\nRisk: {{risk.grass_pollen}}"
        }
      ]
    },
    {
      "type": "section",
      "fields": [
        {
          "type": "mrkdwn",
          "text": "*🌿 Weed Pollen*\nCount: {{count.weed_pollen}} grains/m³\nRisk: {{risk.weed_pollen}}"
        },
        {
          "type": "mrkdwn",
          "text": "*📅 Updated*\n{{timestamp}}"
        }
      ]
    },
    {
      "type": "context",
      "elements": [
        {
          "type": "mrkdwn",
          "text": "Threshold exceeded • Cooldown: {{cooldown_hours}}h • _Pollen Alert MCP_"
        }
      ]
    }
  ]
}
```

**Daily Summary** uses the same Block Kit format but lists all locations in a single message.

---

### LINE (Messaging API)

**Endpoint:** `https://api.line.me/v2/bot/message/push`

**Headers:**
```
Authorization: Bearer {{channel_access_token}}
Content-Type: application/json
```

**Realtime Alert Payload:**
```json
{
  "to": "{{user_id}}",
  "messages": [
    {
      "type": "flex",
      "altText": "⚠️ Pollen Alert: {{location.name}}",
      "contents": {
        "type": "bubble",
        "header": {
          "type": "box",
          "layout": "vertical",
          "contents": [
            {
              "type": "text",
              "text": "⚠️ Pollen Alert",
              "weight": "bold",
              "size": "lg"
            },
            {
              "type": "text",
              "text": "{{location.name}}",
              "size": "sm",
              "color": "#666666"
            }
          ]
        },
        "body": {
          "type": "box",
          "layout": "vertical",
          "contents": [
            {
              "type": "box",
              "layout": "horizontal",
              "contents": [
                { "type": "text", "text": "🌳 Tree", "flex": 2 },
                { "type": "text", "text": "{{count.tree_pollen}}", "flex": 1 },
                { "type": "text", "text": "{{risk.tree_pollen}}", "flex": 2, "align": "end" }
              ]
            },
            {
              "type": "box",
              "layout": "horizontal",
              "contents": [
                { "type": "text", "text": "🌾 Grass", "flex": 2 },
                { "type": "text", "text": "{{count.grass_pollen}}", "flex": 1 },
                { "type": "text", "text": "{{risk.grass_pollen}}", "flex": 2, "align": "end" }
              ]
            },
            {
              "type": "box",
              "layout": "horizontal",
              "contents": [
                { "type": "text", "text": "🌿 Weed", "flex": 2 },
                { "type": "text", "text": "{{count.weed_pollen}}", "flex": 1 },
                { "type": "text", "text": "{{risk.weed_pollen}}", "flex": 2, "align": "end" }
              ]
            }
          ]
        },
        "footer": {
          "type": "box",
          "layout": "vertical",
          "contents": [
            {
              "type": "text",
              "text": "Updated: {{timestamp}}",
              "size": "xs",
              "color": "#AAAAAA"
            }
          ]
        }
      }
    }
  ]
}
```

---

### FCM Push Notification (Firebase Cloud Messaging)

**Endpoint:** `https://fcm.googleapis.com/fcm/send`

**Headers:**
```
Authorization: key={{server_key}}
Content-Type: application/json
```

**Realtime Alert Payload:**
```json
{
  "to": "{{device_token}}",
  "notification": {
    "title": "⚠️ Pollen Alert: {{location.name}}",
    "body": "Tree: {{risk.tree_pollen}} ({{count.tree_pollen}}), Grass: {{risk.grass_pollen}} ({{count.grass_pollen}}), Weed: {{risk.weed_pollen}} ({{count.weed_pollen}})"
  },
  "data": {
    "location": "{{location.name}}",
    "tree_count": "{{count.tree_pollen}}",
    "grass_count": "{{count.grass_pollen}}",
    "weed_count": "{{count.weed_pollen}}",
    "tree_risk": "{{risk.tree_pollen}}",
    "grass_risk": "{{risk.grass_pollen}}",
    "weed_risk": "{{risk.weed_pollen}}",
    "timestamp": "{{timestamp}}"
  }
}
```

**Daily Summary** uses the same structure with a different title (`🌿 Daily Pollen Summary`) and a body summarizing all locations.

---

## n8n Setup Instructions

### Option A: Docker Self-Hosted

1. **Start n8n with Docker:**

```bash
docker run -d \
  --name n8n \
  --restart unless-stopped \
  -p 5678:5678 \
  -v n8n_data:/home/node/.n8n \
  -e N8N_ENCRYPTION_KEY="your-random-encryption-key" \
  -e AMBEE_API_KEY="your-ambee-api-key" \
  docker.n8n.io/n8nio/n8n
```

2. **Access the editor:** Open `http://localhost:5678` in your browser.

3. **Create credentials:**
   - Go to **Settings → Credentials**
   - Add **Header Auth** credential for Ambee API:
     - Name: `Ambee API`
     - Header Name: `x-api-key`
     - Header Value: `{{$env.AMBEE_API_KEY}}`
   - Add **SMTP** credential for email notifications
   - Add **Slack Webhook** credential (if using Slack)

4. **Import the workflow:**
   - Click **+ Add Workflow**
   - Build the workflow following the [node breakdown above](#node-by-node-breakdown), or import a JSON workflow file if one is provided

5. **Configure the Set node** with your [user configuration JSON](#user-configuration-schema).

6. **Activate the workflow** using the toggle in the top-right corner.

### Option B: n8n Cloud

1. Sign up at [n8n.io/cloud](https://n8n.io/cloud)
2. Create a new workflow
3. Add credentials under **Settings → Credentials** (same as above, but skip the `$env` references — enter values directly)
4. Build and activate the workflow

### Environment Variables Reference

| Variable | Required | Description |
|----------|----------|-------------|
| `AMBEE_API_KEY` | Yes | Your Ambee API key |
| `N8N_ENCRYPTION_KEY` | Yes (Docker) | Encryption key for stored credentials |
| `SMTP_HOST` | If email enabled | SMTP server hostname |
| `SMTP_PORT` | If email enabled | SMTP port (587 for TLS) |
| `SMTP_USER` | If email enabled | SMTP username |
| `SMTP_PASS` | If email enabled | SMTP password |
| `SLACK_WEBHOOK_URL` | If Slack enabled | Slack incoming webhook URL |
| `LINE_CHANNEL_TOKEN` | If LINE enabled | LINE Messaging API channel access token |
| `FCM_SERVER_KEY` | If FCM enabled | Firebase Cloud Messaging server key |

---

## Future Enhancements

- **Multi-user support** — Store per-user configs in a database (PostgreSQL/SQLite) and loop over users in the workflow
- **Web dashboard** — Build a simple frontend to let users manage locations, thresholds, and notification preferences
- **Historical tracking** — Log pollen data to a time-series database for trend analysis and "this time last year" comparisons
- **AI-powered summaries** — Use an LLM (via n8n's AI nodes or the Pollen Alert MCP server itself) to generate natural-language daily briefings
- **Medication reminders** — Trigger reminders to take antihistamines when levels are predicted to rise
- **Multi-day forecast** — Use the Ambee forecast endpoint to alert users about upcoming high-pollen days
- **Google Calendar integration** — Check the user's calendar and warn if outdoor events coincide with high pollen
- **Workflow export** — Provide a ready-to-import n8n JSON workflow file in this repository
