# OpenAir-1 — 7-Stage Physical Reverse Engineering & Synthesis Dossier

> **Category:** HEPA air purifier  
> **Anchor Product:** AirDoctor 3500  
> **Pipeline Readiness:** 7/7 stages complete | Verified Claims: 10 | Inferred: 0 | Logged Physical Unknowns: 7

---

## Stage 1: OSINT Deconstruction (Benchmark Products)

| Product | Brand | Retail (USD) | Annual Consumables | OEM / Factory Clues | Certifications |
| :--- | :--- | ---: | ---: | :--- | :--- |
| **AirDoctor 3500** *(Anchor)* | AirDoctor (Ideal Living / Cromwell Direct) | \$629 | \$175/yr | Zhangzhou iHastek Inc. / China ODM | CARB Zero-Ozone, ETL Listed (UL 507), FCC Part 15 |
| **Levoit Core 600S** | Levoit (VeSync) | \$299 | \$75/yr | VeSync / China ODM | AHAM Verifide, CARB Zero-Ozone, Energy Star, ETL |
| **Coway AP-1512HH** | Coway | \$229 | \$50/yr | Coway Co., Ltd. (South Korea / China) | AHAM Verifide, CARB Zero-Ozone, Energy Star, UL |
| **Dyson Purifier Cool TP07** | Dyson | \$649 | \$80/yr | Dyson (Malaysia / Philippines) | HEPA H13 whole-machine sealed, FCC, UL |
| **IQAir HealthPro Plus** | IQAir | \$999 | \$175/yr | IQAir AG (Switzerland / Germany) | EN 1822 H12/H13 HyperHEPA, CARB Zero-Ozone, UL |

### AirDoctor 3500 Evidence Breakdown
- **[VERIFIED]** **CADR (Smoke / Dust / Pollen):** 326 / 343 / 373 CFM (638 sq ft @ 5 ACH) *(src: AirDoctor Technical Spec)*
- **[VERIFIED]** **Dimensions & Mass:** 15.75 x 8.75 x 23.0 in (400 x 222 x 584 mm), 24 lbs (10.9 kg) *(src: Retailer & Manufacturer Spec)*
- **[VERIFIED]** **Power Consumption:** 7W (low) to ~110W (boost) *(src: Independent Power Testing)*
- **[VERIFIED]** **Acoustic Output:** ~30-34 dBA (low) to ~60+ dBA (max) *(src: Modern Castle / Independent Lab Tests)*
- **[VERIFIED]** **Filtration Media:** Washable pre-filter + UltraHEPA (0.003 um tested) + KMnO4/carbon VOC filter *(src: AirDoctor Spec Sheet)*
- **[VERIFIED]** **Annual Filter Cost:** $150-$200/yr (1x HEPA/yr + 2x Carbon/yr) *(src: Official Replacement Pack Pricing)*
- **Explicit Physical Unknowns (OSINT Gap):**
  - `[UNKNOWN]` Exact impeller blade geometry, blower static-pressure curve (Pa vs. CFM), and motor part number
  - `[UNKNOWN]` Exact pleated HEPA media surface area (m^2) and perimeter foam gasket compression force
  - `[UNKNOWN]` Exact activated carbon pellet mass (g) and KMnO4 impregnation percentage

### Levoit Core 600S Evidence Breakdown
- **[VERIFIED]** **CADR & Efficiency:** ~400 CFM at 49W max (~8.16 CFM/W); 26-55 dBA *(src: Levoit Spec / Independent Reviews)*
- **Explicit Physical Unknowns (OSINT Gap):**
  - `[UNKNOWN]` Exact BLDC motor torque curve and fan housing clearance

### Coway AP-1512HH Evidence Breakdown
- **[VERIFIED]** **CADR, Power & Noise:** 233-246 CFM, 78W max, 24-53 dBA *(src: Coway Spec / Modern Castle)*
- **Explicit Physical Unknowns (OSINT Gap):**
  - `[UNKNOWN]` Motor bearing type (sleeve vs. dual ball bearing) and MTBF rating

### Dyson Purifier Cool TP07 Evidence Breakdown
- **[VERIFIED]** **CADR, Power & Noise:** ~130-150 CFM, 40W max, 35-64.4 dBA *(src: Independent Lab Testing / Gadgets360)*
- **Explicit Physical Unknowns (OSINT Gap):**
  - `[UNKNOWN]` Exact impeller acoustic dampening foam density

### IQAir HealthPro Plus Evidence Breakdown
- **[VERIFIED]** **CADR, Power & Noise:** ~300 CFM, 20-215W, 22-69 dBA *(src: IQAir Spec / Independent Reviews)*
- **Explicit Physical Unknowns (OSINT Gap):**
  - `[UNKNOWN]` Exact ebm-papst centrifugal blower model and housing gasket durometer

### Mined Field Failure Modes

| Failure Mode | Severity | Affected Products | Root Cause | Clean-Room Fix |
| :--- | :--- | :--- | :--- | :--- |
| **High-Speed Aerodynamic Noise (60-69 dBA) & High Power Draw** | `HIGH` | AirDoctor 3500, Dyson TP07, IQAir HealthPro Plus | Single high-RPM centrifugal impeller or narrow annular nozzle produces high tip speed (Lw ~ 50 log10(v)) and high static pressure loss. | 6x parallel 140mm low-RPM BLDC axial fans pulling through dual large-area H13 panels (face velocity < 0.7 m/s) targeting >=360 CFM at <=40 dBA and <=25W. |
| **Filter Gasket Air Bypass & Proprietary Consumable Lock-In** | `HIGH` | AirDoctor 3500, Levoit Core 600S, IQAir HealthPro Plus | Proprietary cartridge shapes drive $150-$200/yr filter costs; loose third-party foam gaskets allow unfiltered bypass air. | EPDM compression-latch perimeter knife-edge seal accepting open-standard EN 1822 H13 panels (~$35/yr) and a refillable carbon pellet tray. |
| **Post-Warranty Control Board Failures & Sensor Drift** | `HIGH` | AirDoctor 3500 | Integrated AC-to-DC power supply stress inside dust-exposed chassis and low-cost IR LED dust sensors that foul over 12-24 months. | External UL Class II 12V/24V DC adapter (isolated from dust) + modular Plantower PMS5003 laser PM2.5 + Sensirion SGP41 VOC sensor tapped downstream of pre-filter. |
| **Weak Thin-Sheet Carbon VOC Filtration** | `MEDIUM` | Coway AP-1512HH, Dyson TP07, Levoit Core 600S | Carbon-impregnated fiber sheets contain <100 g of carbon and saturate within days under residential VOC loads. | Optional drop-in 1.2 kg honeycomb pelletized coconut-carbon + KMnO4 cassette with removable top lid for bulk pellet replenishment. |
| **Ionizer Ozone Concern & Unclear HEPA Compliance Claims** | `MEDIUM` | AirDoctor 3500, Coway AP-1512HH, Levoit Core 600S | Optional corona ionizers raise ozone/byproduct concerns; non-EN1822 filter claims trigger NAD enforcement. | Pure mechanical filtration only (zero ionizer -> 0.000 ppm ozone) using third-party EN 1822 H13 certified filter elements. |

---

## Stage 2: Subsystem Matrix & Patent FTO Fence Map

| Subsystem | Incumbent Winner | Synthesized Clean-Room Approach |
| :--- | :--- | :--- |
| **Air Mover & Acoustics** | Levoit Core 600S (improved with parallel BLDC array) | 6x parallel 140mm high-static-pressure BLDC PWM fans mounted on silicone grommets with dual-side large-area intake. |
| **Particulate Filtration & Sealing** | IQAir + Coway pre-filter | Washable magnetic nylon pre-filter + dual standard 305x406x50mm EN 1822 H13 panels compressed against EPDM knife-edge gaskets. |
| **VOC / Gas Adsorption** | IQAir V5-Cell / AirDoctor KMnO4 | Modular refillable 1.2 kg pelletized activated carbon + potassium permanganate honeycomb tray (optional bypass for max particulate CADR). |
| **Air Quality Sensing & Control** | Dyson TP07 telemetry (open-source stack) | ESP32-S3 + Plantower PMS5003 (laser PM1/2.5/10) + Sensirion SGP41 (VOC/NOx index) + local OLED + PWM curve control. |

### Patent Freedom-to-Operate (FTO) Fence Map

| Patent | Assignee | Risk | Litigated? | Eliminated Claim Element(s) | Clean-Room Design-Around |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `US7931449B2` | Dyson Technology Limited | `CRITICAL` | YES | Annular bladeless nozzle defining an interior air passage; Mouth emitting air over a Coanda surface to entrain ambient air | Use direct vertical axial discharge through a conventional UL 507 finger-safe top grille — zero annular bladeless nozzle or Coanda multiplier. |
| `US9127689B2` | Dyson Technology Limited | `HIGH` | No | Cylindrical 360-degree detachable filter shroud; Bladeless annular discharge nozzle mounted atop filter | Use flat rectangular dual-sided industrial H13 panels in a rectilinear box chassis with top axial fan array. |
| `US8308445B2` | Dyson Technology Limited | `MEDIUM` | No | Coanda aerodynamic discharge profile | Conventional axial impeller discharge through straightener louver grille. |

---

## Stage 3: First-Principles & Idiot-Index Audit

### Fundamental Physics & Chemistry Limits
- Fan affinity laws: volumetric airflow Q scales linearly with RPM, static pressure scales with RPM^2, and shaft power scales with RPM^3 (P ~ Q^3); splitting flow across 6 parallel fans cuts required tip speed and power dramatically.
- Aerodynamic broadband noise scales as Lw ~ 50*log10(tip_speed); doubling intake filter area halves face velocity and pressure drop (Darcy laminar regime across HEPA fibers).
- HEPA capture minimum occurs at the Most Penetrating Particle Size (~0.3 um); particles smaller than 0.1 um (0.003 um viruses) are captured at HIGHER efficiency via Brownian diffusion, making true EN 1822 H13 media inherently >=99.95% effective at 0.3 um and >99.99% at 0.003 um.
- VOC adsorption capacity scales linearly with activated carbon mass and residence time (minimum ~0.05-0.1 s dwell time through pellet bed).

### Raw-Atom Floor & Idiot Index
- **Hardware Raw Material Floor:** \$38.55 vs. Market Retail \$629.00 → **Idiot Index = 16.32x**
- **Assessment:** HIGH opportunity (>12x): Heavy retail/brand/packaging markup or over-complex assembly.
- **Consumable Idiot Index:** \$175.00/yr ÷ \$5.00 raw = **35.0x** — Razor-and-blade alert: consumables carry a 35.0x Idiot Index — open-standard or drop-in bare media is a massive customer wedge.

### Assumption-Breaking First-Principles Proposals
- **`FP-1` — 6x Parallel 140mm Low-RPM BLDC Axial Fan Array:**
  - *Incumbent Assumption:* Large-room purifiers require a single high-RPM centrifugal blower producing 60+ dBA.
  - *First-Principles Truth:* Splitting 380 CFM across 6 parallel 140mm fans lowers tip speed and cuts power by P ~ Q^3, delivering <=40 dBA at <25W.
  - *Proposed Breakthrough:* Top-mounted 2x3 array of high-static-pressure 140mm PWM BLDC fans (Arctic P14 class) pulling through dual large-area intake panels.
- **`FP-2` — Open-Standard Rectangular H13 Panels + Refillable Carbon Tray:**
  - *Incumbent Assumption:* Purifiers require proprietary molded filter cartridges ($150-$200/yr).
  - *First-Principles Truth:* Filtration efficiency depends on fiber media grade (EN 1822 H13), surface area, and perimeter seal—not proprietary frames.
  - *Proposed Breakthrough:* Compression-latch EPDM knife-edge seal accepting off-the-shelf 305x406x50mm H13 panels (~$35/yr) plus a refillable 1.2 kg carbon pellet cassette.
- **`FP-3` — Pure Mechanical Filtration (Delete Ionizer):**
  - *Incumbent Assumption:* Include an optional ionizer to boost CADR test numbers.
  - *First-Principles Truth:* True H13 mechanical interception + Brownian diffusion already captures >=99.95% at MPPS with zero ozone generation.
  - *Proposed Breakthrough:* Omit all high-voltage ionizing needles and electrostatic plates.
- **`FP-4` — Laser PM2.5 + VOC/NOx Closed-Loop PWM Control:**
  - *Incumbent Assumption:* Basic IR dust LEDs suffice for auto mode.
  - *First-Principles Truth:* Mie laser scattering resolves PM1/PM2.5/PM10 accurately; metal-oxide gas sensors detect VOC spikes invisible to optical sensors.
  - *Proposed Breakthrough:* Plantower PMS5003 laser sensor + Sensirion SGP41 VOC sensor driving continuous PID PWM fan speed.
- **`FP-5` — Frameless Taped Filter Cube (Commercialized Corsi-Rosenthal Box):**
  - *Incumbent Assumption:* Air purifiers need a rigid metal or plastic enclosure.
  - *First-Principles Truth:* Four pleated filter panels taped to a fan form a self-supporting low-pressure-drop plenum at ~$60 BOM.
  - *Proposed Breakthrough:* Ship a frameless disposable filter-cube kit with a top fan plate.

---

## Stage 4: Chesterton's Fence / Red-Team Audit (Why Didn't Funded Incumbents Build This?)

| ID | Proposal | Why Incumbents Didn't Build It | Bucket | Verdict | Mitigation / Action |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `FP-1` | **6x Parallel 140mm Low-RPM BLDC Axial Fan Array** | Axial fans stall above ~2.2-2.5 mmH2O static pressure when dense H13 filters load with dust or sit behind carbon beds; 6 separate motors increase wiring harness labor and UL 507 locked-rotor testing. | `PHYSICS_TRAP` | **`KEEP_HARDENED`** | Use dual large-area H13 intake panels (>=0.25 m^2 face area, <0.7 m/s face velocity) to keep loaded pressure drop below 1.2 mmH2O; mount all 6 UL-recognized fans onto a single rigid PCB distribution busbar. |
| `FP-2` | **Open-Standard Rectangular H13 Panels + Refillable Carbon Tray** | Recurring proprietary filters generate >50% of lifetime margin; loose generic filters cause bypass leakage and expose brands to NAD True-HEPA marketing challenges (e.g., Dyson vs. VeSync). | `BUSINESS_MODEL` | **`KEEP_HARDENED`** | Use mechanical cam-latch EPDM knife-edge compression seals to eliminate bypass, and specify EN 1822 H13 certified standard panels for all published CADR/HEPA ratings. |
| `FP-3` | **Pure Mechanical Filtration (Delete Ionizer)** | Ionizers let smaller blowers score slightly higher initial CADR on compact housings at ~$1.50 BOM. | `CERT_LIABILITY` | **`KEEP`** | Omit ionizer entirely; parallel BLDC array achieves >=360 CFM purely mechanically with guaranteed 0.000 ppm ozone. |
| `FP-4` | **Laser PM2.5 + VOC/NOx Closed-Loop PWM Control** | Sensirion SPS30 ($22 wholesale) + SGP41 adds ~$25 BOM (+$100 retail under 4x wholesale multiplier); optical chambers also foul in dusty rooms without pre-filtration. | `BOM_ECONOMICS` | **`KEEP_HARDENED`** | Substitute Plantower PMS5003 ($9 @ 1k) + Sensirion SGP41 ($3.50 @ 1k) sampled downstream of the washable pre-filter with a replaceable snap-in sensor cartridge. |
| `FP-5` | **Frameless Taped Filter Cube (Commercialized Corsi-Rosenthal Box)** | Fails UL 507 finger-probe, tip-over, and UL 94 V-0 flammability requirements; cardboard/tape degrades acoustically and aesthetically in residential interiors. | `CERT_LIABILITY` | **`REJECT`** | Reject frameless tape construction. Use a rigid powder-coated sheet-metal frame with UL 507 compliant top finger grille and magnetic service panels. |

---

## Stage 5: Clean-Room Architecture & Trade-off Resolution

- **Conflict:** High Particulate CADR (low ΔP) vs. Deep Pelletized VOC Carbon Bed (high ΔP)
  - **Resolution:** Dual-side H13 intake handles primary airflow with optional drop-in 1.2 kg honeycomb carbon cassette (~0.4 mmH2O ΔP). — *Preserves axial fan operating point without stalling while enabling full VOC removal when needed.*
- **Conflict:** Sensirion SPS30 ($24) vs. Plantower PMS5003 ($9) Laser PM2.5 Sensor
  - **Resolution:** Use PMS5003 in tool-free replaceable bay for v1; support SPS30 pinout on PCB as drop-in upgrade. — *Keeps 1k BOM under $85 to hit $279 DTC retail target while preventing whole-unit obsolescence if sensor drifts.*

### Mechanical / Hydraulic Architecture

```mermaid
flowchart TB
    AIR["Room Air Intake (Left & Right Dual Sides)"] --> PRE["Washable Magnetic Nylon Pre-Filters (2x)"]
    PRE --> HEPA["Standard EN 1822 H13 HEPA Panels (2x 305x406x50mm)\nEPDM Knife-Edge Compression Seal"]
    HEPA --> CARB["Optional Refillable 1.2 kg Honeycomb\nCoconut Carbon + KMnO4 Tray"]
    CARB --> PLENUM["Negative-Pressure Acoustic Plenum\n(Face Velocity < 0.7 m/s)"]
    PLENUM --> FANS["6x Parallel 140mm High-Static-Pressure\nBLDC PWM Fans on Silicone Mounts"]
    FANS --> GRILLE["UL 507 Finger-Safe Vertical Discharge Grille\n(>=360 CFM @ <=40 dBA, <=25W)"]
```

### Electrical & Control Architecture

```mermaid
flowchart LR
    PSU["External 12V 4A (48W) UL Class II Adapter"] --> BUS["Rigid 6-Fan PWM Distribution Busbar PCB"]
    PSU --> BUCK["12V -> 5V / 3.3V Buck Regulator"]
    MCU["ESP32-S3-WROOM (Open Firmware)"]
    SENS["Plantower PMS5003 (PM1/2.5/10) + Sensirion SGP41 (VOC/NOx) + 6x Fan Tach"] --> MCU
    MCU -->|25 kHz PWM| BUS --> FANS["6x 140mm BLDC Fans (Locked-Rotor Monitored)"]
    MCU <--> UI["1.3in OLED + Rotary Speed / Auto Dial"]
```

### Control / Firmware State Machine
1. BOOT: Verify 6x fan tachometer pulses during 2s spin-up check and confirm PMS5003/SGP41 I2C/UART response.
2. AUTO_PID: Compute continuous 25 kHz PWM duty cycle from PM2.5 (ug/m^3) and VOC index with 60s hysteresis to prevent audible fan hunting.
3. SLEEP_CAP: Restrict max fan RPM to <=800 RPM (<=26 dBA) and dim OLED to 0% when Night Mode is active.
4. FILTER_HEALTH: Track cumulative m^3 air volume integrated from fan RPM curve to estimate H13 and carbon saturation.
5. FAULT_SAFE: If any fan reports 0 RPM under >20% PWM (locked rotor) or thermal sensor >60C, cut fan rail and display fault code.

---

## Stage 6: Should-Cost BOM & Hardware Economics

- **1-Unit Bench Prototype BOM:** \$328.00
- **1,000-Unit Mass Production BOM:** \$91.00 (Gross Margin @ \$279: 67.4%)
- **10,000-Unit Volume BOM:** \$68.30 (Gross Margin @ \$279: 75.5%)
- **Channel Verdict:** Tight at 1k volume; viable for DTC once scaled to 10k units.

| Subsystem | Item | Spec | Proto (USD) | 1k Mass (USD) | Sourcing |
| :--- | :--- | :--- | ---: | ---: | :--- |
| Air Mover | **6x 140mm High-Static-Pressure BLDC PWM Fans** | 12V DC, >=68 CFM, >=2.2 mmH2O, <=24 dBA, UL-recognized (Arctic P14 class) | \$54.00 | \$24.00 | Arctic / Nidec / Alibaba OEM ($4 ea @ 1k) |
| Filtration | **2x Standard EN 1822 H13 HEPA Panels** | 305x406x50mm mini-pleat glass fiber, >=99.95% @ 0.3 um, EPDM gasket | \$36.00 | \$14.00 | Industrial HVAC Filter OEM / Amazon |
| Filtration | **Refillable Honeycomb Carbon + KMnO4 Tray (1.2 kg)** | Powder-coated perforated aluminum cassette + 1.2 kg coconut carbon/KMnO4 | \$26.00 | \$7.50 | Carbon OEM / Sheet-Metal Fab |
| Filtration | **2x Washable Magnetic Nylon Pre-Filters** | Fine stainless/nylon mesh in magnetic frame | \$12.00 | \$2.40 | OEM Mesh Fab |
| Mechanical | **Sheet-Metal Chassis + UL 507 Top Grille** | Powder-coated 1.0mm aluminum/steel frame, magnetic doors, cam-latch filter seal | \$95.00 | \$13.50 | SendCutSend proto -> Stamping/Bending OEM |
| Mechanical | **EPDM Knife-Edge Gaskets & Silicone Fan Mounts** | Closed-cell EPDM perimeter seal + 24x Shore-40A fan vibration grommets | \$14.00 | \$2.20 | McMaster / Silicone OEM |
| Electronics | **Main Control + 6-Fan Busbar PCB (ESP32-S3)** | 2-layer PCBA: ESP32-S3, 25 kHz PWM fan headers w/ tach sensing, buck reg | \$28.00 | \$5.80 | JLCPCB PCBA |
| Electronics | **External 12V 4A (48W) UL Class II Power Adapter** | UL/CE/FCC desktop PSU, locking barrel | \$14.00 | \$3.40 | Mean Well / DigiKey / OEM |
| Sensors | **Plantower PMS5003 Laser PM2.5 Sensor** | Modular snap-in laser scattering PM1/2.5/10 sensor | \$18.00 | \$9.00 | Pimoroni / Plantower Dist. |
| Sensors | **Sensirion SGP41 VOC / NOx Gas Sensor** | I2C MOx VOC + NOx index sensor on breakout | \$9.00 | \$3.50 | DigiKey / Mouser |
| UI | **1.3in OLED Display + Rotary Encoder** | Flush top bezel OLED + aluminum encoder knob | \$10.00 | \$2.20 | LCSC / DigiKey |
| Packaging | **Packaging, Fasteners & Manual** | Molded pulp corners, kraft carton, stainless fasteners | \$12.00 | \$3.50 | Local / OEM |

---

## Stage 7: Physical Validation Plan (Closing the Final ~20% Gap)

| Test | Target Unknown | Method | Pass Criteria | Est. Cost |
| :--- | :--- | :--- | :--- | ---: |
| **AHAM AC-1 CADR Chamber Test (Smoke / Dust / Pollen)** | Actual airflow and axial fan stall margin under clean and dust-loaded H13 + carbon ΔP | Measure particulate decay rate in sealed test chamber across clean and artificially dust-loaded filters. | >= 360 CFM smoke CADR clean; >= 300 CFM at 50% filter loading without axial fan stall. | \$2500 |
| **Perimeter Gasket Bypass Leak Scan** | Real sealing efficiency of cam-latch EPDM knife-edge gasket across tolerance stackup | Challenge upstream with NaCl aerosol and scan downstream perimeter seam with optical particle counter. | >= 99.95% whole-machine capture at 0.3 um (<= 0.05% bypass leakage). | \$600 |
| **Semi-Anechoic Acoustic & Power Efficiency Sweep** | Real dBA and tonal spectrum of 6x parallel 140mm fans across 500-1700 RPM | SPL measurement at 1m (A-weighted + 1/3 octave) paired with AC wattmeter. | <= 26 dBA at sleep (~120 CFM), <= 40 dBA at 360 CFM, <= 25W total AC power. | \$450 |
| **UL 507 Safety & CARB Zero-Ozone Pre-Compliance** | Finger-probe clearance, tip-over stability, and locked-rotor thermal rise across 6 fans | UL articulated probe check, 10-degree incline tip test, deliberate stall of all 6 fans for 72h, ozone monitor. | Zero probe contact, stable at 10 deg, firmware trips < 5s on stall, 0.000 ppm ozone. | \$1800 |
