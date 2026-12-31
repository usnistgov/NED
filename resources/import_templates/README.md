# Existing specimen values by component

> **Generated file: do not edit.** `scripts/list_field_values.py` writes this
> file from `resources/data/specimen.json` and `component.json`. It is a
> snapshot of the data when the script last ran; rerun the script to refresh
> it.

When you fill in the observation template, check here for the spellings
already used for your component and for related components (windows, curtain
walls and storefronts share glazing tags, for example), and reuse one where it
fits rather than recording the same detail a new way. Create a new value only
when none fits, and write it in the form the
[Tag Conventions](../../README.md#tag-conventions) describe.
Values are listed as stored, sorted without regard to case, except that `<`
and `>` are escaped for Markdown (`&lt;` and `&gt;` in this file's source) and
a line break inside a value becomes a space.

See [Using the `import_observation` Command](../../README.md#using-the-import_observation-command)
for the template's columns, and the
[data dictionary](../../ui/assets/data_dictionary.md#specimen) for what each
field means.

## B.20.1.1.A: CFS Exterior walls

**`comp_detail`**

- Ballon framed

**`material`**

- CFS with stucco

**`design_objective`**

- PIDR = 2.5% for building

## B.20.1.1.B: Light-framed wood exterior walls

No values recorded yet.

## B.20.1.1.C: Precast concrete cladding panels

**`comp_detail`**

- Horizontal sliding or ductile connection - Flexing ductile plate - Sealant between joints
- Horizontal sliding or ductile connection - Flexing threaded tie-rod - Sealant between joints
- Horizontal sliding or ductile connection - Sliding connection - Sealant between joints
- Horizontal sliding/swaying - Horizontal slots in structure
- Horizontal sliding/swaying - Threaded rod
- Horizontal sliding/swaying - U-shaped flexural plate (UFP)
- Rocking - Pin connections with tee-shaped energy dissapaters
- Rocking - Vertical slots in panels - No sealant
- Rocking - Vertical slots in panels - Sealant between joints
- Rocking - Vertical slots in structure - No sealant

**`design_objective`**

- "Structural design criteria and detailing conformed to requirements of ASCE 7-10, ACI 318-08, PCI MNL 120-04 and ANSI/AISC 360-05 for regions of high seismicity. Nonlinear time history analyses of the building were conducted and used to predict interstory drift ratios (IDRs) anticipated during design and maximum credible earthquake events and were used to size the joints and design the slotted and flexing rod connections. The expected peak drifts were 2% and 1.1% at the fourth and fifth level, respectively. In terms of forces, the preliminary analysis predicted a short period spectral acceleration SDS of 2.33 g, 1.60 g and 2.84 at the fourth floor, fifth floor, and roof respectively."
- low-damage rocking connections

**`governing_design_standard`**

- ASCE 7-10; ACI 318-08; PCI MNL 120-04; ANSI/AISC 360-05

## B.20.1.2.A: Unreinforced Masonry Parapet

No values recorded yet.

## B.20.1.2.B: Masonry Chimney

No values recorded yet.

## B.20.2.1.A: Dry-glazed stick built windows

**`comp_detail`**

- Insulated glazing units (IGUs) (double-, triple-pane)

**`material`**

- Annealed and laminated
- Fully tempered
- Heat-strengthened
- Laminated

**`design_objective`**

- resilient: sliding detail to accommodate drift
- standard practice

**`governing_design_standard`**

- AAMA/WDMA/CSA 101/I.S.2/A440-22

## B.20.2.2.A: Dry-glazed stick built curtain walls

**`comp_detail`**

- Dry-glazed stick built - Insulated glazing units (IGUs) (double-, triple-pane)
- Dry-glazed stick built - Monolithic (single-pane)
- Structural sealant glazing (SSG) - Insulated glazing units (IGUs) (double-, triple-pane)
- Structural sealant glazing (SSG) - Monolithic (single-pane)

**`material`**

- Annealed
- Annealed and laminated
- Fully tempered
- Heat-strengthened
- Heat-strengthened and laminated

**`governing_design_standard`**

- International Building Code (2000)
- International Building Code (2003)
- NZS 4284

## B.20.2.2.B: Semi-unitized curtain walls

No values recorded yet.

## B.20.2.2.C: Unitized curtain walls

No values recorded yet.

## B.20.2.3.A: Dry-glazed stick built storefronts

**`comp_detail`**

- Dry-glazed stick built - Insulated glazing units (IGUs) (double-, triple-pane)
- Dry-glazed stick built - Monolithic (single-pane)

**`material`**

- Annealed
- Fully tempered

**`governing_design_standard`**

- International Building Code (2006)

## B.20.3.1.A: Exterior Glazed Doors & Entrances - Swinging

No values recorded yet.

## B.20.3.2.A: Exterior Solid Doors - Swinging

**`comp_detail`**

- Swinging - Fire-rated

**`material`**

- Steel

## B.20.3.4.A: Exterior doors - Roll-up/Slide-up

**`comp_detail`**

- Roll-up/slide-up - Fire-rated
- Roll-up/slide-up - Not fire-rated

**`material`**

- Steel

**`design_objective`**

- PIDR = 2.5% for building
- standard practice

**`governing_design_standard`**

- NFPA 80

## B.30.1.1.A: Concrete tile roof

**`comp_detail`**

- Secured

**`material`**

- Concrete tile - Flat
- Concrete tile - Mission

**`design_objective`**

- Sustain a 0.8g lateral roof acceleration (UBC 1994 component force, Ip = 1.0)

**`governing_design_standard`**

- Uniform Building Code (1994)

## B.30.1.1.B: Clay tile roof

**`comp_detail`**

- Secured

**`material`**

- Clay tile - One-piece S
- Clay tile - Two-piece mission

**`design_objective`**

- Sustain a 0.8g lateral roof acceleration (UBC 1994 component force, Ip = 1.0)

**`governing_design_standard`**

- Uniform Building Code (1994)

## C.10.1.1.A: CFS interior partition

**`comp_detail`**

- Full height - Fixed
- Full height - Rocking
- Full height - Sliding
- Partial height - Fixed

**`material`**

- Cold-formed steel stud with gypsum sheathing

**`design_objective`**

- common United States practice:
- drywall partitions typically used in Japanese building constructions
- Low-damage steel-framed drywall
- New Zealand standard practice

**`governing_design_standard`**

- ASTM C754-11

## C.10.1.1.B: Wood light framed interior partition

**`comp_detail`**

- Full height - Fixed
- Full height - Sliding

**`material`**

- Wood stud with gypsum sheathing

**`design_objective`**

- Low-damage timber framed drywall
- New Zealand standard practice

## C.10.1.1.C: Masonry interior partition walls

**`comp_detail`**

- Full height - Fixed
- Full height - Rocking

**`material`**

- Clay brick

## C.10.2.1.A: Interior doors - Swinging

**`comp_detail`**

- Swinging - Fire-rated
- Swinging - Not fire-rated

**`material`**

- Steel
- Wood

**`design_objective`**

- standard practice

**`governing_design_standard`**

- ANSI/SDI A250.8-23; NAAMM HMMA 810-09

## C.10.2.1.B: Interior doors - Sliding/folding

**`comp_detail`**

- Sliding/folding - Not fire-rated

**`material`**

- Glazed

## C.20.1.1.A: Prefabricated Steel Stairs

**`comp_detail`**

- Regular (scissors) - Drift compatible
- Regular (scissors) - Simply supported

**`material`**

- Steel

**`design_objective`**

- PIDR = 2.5%
- PIDR = 2.5% for building

## C.20.1.1.B: Precast Concrete Stairs

**`comp_detail`**

- Regular (straight-run)

**`material`**

- Reinforced concrete

**`design_objective`**

- 4x yield displacement
- characterize performance of the stairs if the seismic gap failed and the bottom landing was prevented from sliding as intended
- PIDR = 4.0% (Maximum considered)

## C.20.1.1.C: Monolithic Cast in Place concrete Stairs

No values recorded yet.

## C.20.1.1.D: Hybrid Stair (steel stringers and concrete treads)

**`comp_detail`**

- Regular (scissors) - Simply supported
- Regular (straight-run)

**`material`**

- Steel

## C.30.1.1.A: Interior Wall Finish

No values recorded yet.

## C.30.1.1.B: Wall bottom track firestop seals

No values recorded yet.

## C.30.1.2.A: Interior Wall Finish

No values recorded yet.

## C.30.1.2.B: Wall bottom track firestop seals

No values recorded yet.

## C.30.2.1.A: Generic Floor Covering

No values recorded yet.

## C.30.2.7.A: Raised access floor

No values recorded yet.

## C.30.3.1.A: Hard mounted ceilings

No values recorded yet.

## C.30.3.2.A: Suspended ceilings

**`comp_detail`**

- Floating
- Floating - SDC C
- Partially fixed - 3/8" clearance - SDC D/E/F
- Partially fixed - Braced
- Partially fixed - SDC D/E/F
- Perimeter-fixed
- Perimeter-fixed - Hostpital detail
- Perimeter-fixed - Laterally braced - Hospital detail
- Perimeter-fixed - Not seismically detailed

**`material`**

- Ceiling tile
- Ceiling tile - Heavy-weight (&gt;= 4 psf)
- Ceiling tile - Light-weight (&lt;= 2 psf)
- Ceiling tile - Medium-weight (2 - 4 psf)
- Drywall ceiling

**`size_class`**

- &gt; 1000 ft² and &lt;= 2500 ft²
- &gt; 144 ft² and &lt;= 1000 ft²
- &lt;= 144 sqft

**`design_objective`**

- meet requirements of the International Building Code (2000) for Seismic Design Categories D, E and F and meet the CISCA (1992) requirements for seismic zones 3 and 4
- PIDR = 2.5% for building
- PIDR = 2.5% for building. Ceiling design for seismic design category D-F
- PIDR = 2.5% for building. Ceiling design with minimal or no seismic provisions, compression braces not used. Seismic design category A
- PIDR = 2.5% for building. Ceiling design with minimal or no seismic provisions, compression braces not used. Seismic design category C
- PIDR = 2.5% for building. Ceiling designed and installed as diaphragm.
- PIDR = 2.5% for building. Ceiling were hospital-rated seismically designed, beyond design for seismic design category D-F

**`governing_design_standard`**

- ASTM E580
- ASTM E580 (2014)
- ASTM E580/E580M-11b
- International Building Code (2000)

## D.10.1.1.A: Traction Elevators

**`comp_detail`**

- Traction

**`material`**

- Heavy-weight (metal)

**`governing_design_standard`**

- ASME A17.1

## D.10.1.1.B: Hydraulic Elevators

No values recorded yet.

## D.20.2.1.A: Domestic Water Piping - Horizontal Mains and Branches

No values recorded yet.

## D.20.2.2.A: Domestic Water Piping - Horizontal Mains and Branches

**`comp_detail`**

- Braced - Threaded
- Braced - Welded
- Unbraced - Threaded
- Unbraced - Welded

**`material`**

- Schedule 40 ASTM A53Grade B black steel pipe

**`size_class`**

- 3-4 in diameter

## D.20.3.1.A: Sanitary Waste Piping

No values recorded yet.

## D.20.9.1.A: Gas piping - Horizontal Mains and Branches

**`material`**

- Flexible corrugated stainless steel tubing piping
- Schdeule 40 steel black iron piping

**`size_class`**

- Small (&lt;= 1 inch diameter)

**`design_objective`**

- PIDR = 2.5% for building

## D.30.3.1.A: Chiller

No values recorded yet.

## D.30.3.1.B: Cooling Towers

**`comp_detail`**

- Mechanical draft

## D.30.3.2.A: Cooling System Direct Expansion Compressor

No values recorded yet.

## D.30.4.1.A: HVAC Ducting

No values recorded yet.

## D.30.4.1.B: HVAC Drop/Diffuser

No values recorded yet.

## D.30.4.1.C: HVAC in-line fan

No values recorded yet.

## D.30.4.1.D: HVAC VAV Box

No values recorded yet.

## D.30.4.2.A: Exhaust Fan

No values recorded yet.

## D.30.4.3.A: Steam piping - Horizontal Mains and Branches

No values recorded yet.

## D.30.4.4.A: HVAC hot water piping - Horizontal Mains and Branches

No values recorded yet.

## D.30.4.5.A: HVAC chilled water piping - Horizontal Mains and Branches

No values recorded yet.

## D.30.5.2.A: Air Handling Unit

No values recorded yet.

## D.30.6.7.A: HVAC Control Panel

No values recorded yet.

## D.40.1.1.A: Fire Sprinkler Water Piping - Horizontal Mains and Branches

**`comp_detail`**

- Braced
- Braced - Grooved joints
- Braced - Pressure joints
- Unbraced

**`material`**

- Black iron
- CPVC
- Steel

**`governing_design_standard`**

- NFPA 13 (2010)
- NZS 4541 (2020)

## D.40.1.1.B: Fire Sprinkler Drop Standard Threaded Steel

No values recorded yet.

## D.40.1.1.C: Fire sprinkler piping Tee-joint

**`comp_detail`**

- Cement joint
- Grooved coupling
- Threaded joint

**`material`**

- Black iron
- CPVC
- Steel

**`size_class`**

- 1 inch diameter
- 2 inch diameter
- 3/4 inch diameter
- 4 inch diameter
- 6 inch diameter

## D.40.1.1.D: Fire sprinkler piping straight joint

**`comp_detail`**

- Brazed copper joint
- Grooved coupling
- Threaded joint

**`material`**

- Copper
- Steel

**`size_class`**

- 1 inch diameter
- 2 inch diameter
- 4 inch diameter

## D.40.1.1.E: Fire sprinkler piping elbow joint

**`comp_detail`**

- Grooved coupling

**`material`**

- Steel

**`size_class`**

- 6 inch diameter

## D.40.1.1.F: Fire sprinkler wire brace

**`material`**

- Steel

**`size_class`**

- 0.08 inch diameter
- 1/4 inch diameter
- 1/5 inch diameter
- 1/8 inch diameter
- 12 gauge
- 7x19 (1/8 in. diameter strands)

## D.40.1.1.G: Fire sprinkler threaded hanger rods

**`comp_detail`**

- Threaded rods

**`material`**

- Steel

**`size_class`**

- 3/8 inch diameter
- 5/8 inch diameter

## D.40.1.1.H: Fire sprinkler structural braces

**`comp_detail`**

- Channel
- Tube

**`material`**

- Steel

**`size_class`**

- 1-1/3 inch outer-dia, 1/8 inch thickness
- 1-3/5 x1-3/5x0.06 inch
- 6/7x1-5/8x0.06 inch

## D.40.1.1.I: Fire Sprinkler Water Piping - Risers

No values recorded yet.

## D.50.1.1.A: Transformer

No values recorded yet.

## D.50.1.2.A: Motor control center

**`comp_detail`**

- Floor mounted - Rigid or spring vibration isolated

## D.50.1.2.B: Low Voltage Switchgears

**`comp_detail`**

- Mounted on a bus canister on a steel supporting frame

**`governing_design_standard`**

- Q/GDW 11132-2013

## D.50.1.2.C: Distribution Panel

No values recorded yet.

## D.50.1.2.D: Cable trays

**`comp_detail`**

- Horizontal distribution system - Braced

**`material`**

- Steel

## D.50.2.2.A: Pendant Lighting

No values recorded yet.

## D.50.9.2.A: Battery Rack

No values recorded yet.

## D.50.9.2.B: Battery Charger

No values recorded yet.

## D.50.9.2.C: Diesel Generator

No values recorded yet.

## E.20.2.2.A: Modular Office Work Stations

No values recorded yet.

## E.20.2.2.B: Content on Shelves

No values recorded yet.

## E.20.2.2.C: Electronic Equipment

No values recorded yet.

## E.20.2.2.D: Bookcase

No values recorded yet.

## E.20.2.2.E: Filing cabinet

No values recorded yet.

## F.10.1.2.A: Storage racks

No values recorded yet.
