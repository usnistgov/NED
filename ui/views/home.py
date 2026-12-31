import streamlit as st

from db import get_database_totals


def render() -> None:
    totals = get_database_totals()

    # A horizontal container rather than columns: columns split the row into
    # fixed fractions, which strands a wide gap between the logo and the title.
    with st.container(horizontal=True, vertical_alignment='center', gap='small'):
        st.image('assets/logo.png', width=90)
        st.markdown(
            '<div class="ned-header"><h1>Nonstructural Element Database</h1></div>',
            unsafe_allow_html=True,
        )

    st.markdown('---')

    st.markdown('### What is NED?')
    st.markdown(
        """
        The **Nonstructural Element Database (NED)** is a curated relational database collecting experimental,
        analytical, and historic performance data on nonstructural building elements. It is designed to support
        the development and validation of **seismic fragility and consequence models** for use in loss
        estimation frameworks such as FEMA P-58.

        NED expands significantly upon the FEMA P-58 nonstructural database, providing a structured,
        traceable, and openly accessible resource for the earthquake engineering research community.
        """
    )

    m1, m2, m3, _ = st.columns([1, 1, 1, 3])
    m1.metric('Specimens Tested', f'{totals["specimens"]:,}')
    m2.metric('Observations', f'{totals["observations"]:,}')
    m3.metric('Fragility Models', f'{totals["fragility_models"]:,}')

    st.markdown('---')

    st.markdown('### Key Features')
    col1, col2 = st.columns(2)

    with col1:
        st.markdown(
            """
            **Comprehensive Data Coverage**
            Over 2,000 experimental data points spanning mechanical, electrical, plumbing,
            architectural finishes, furnishings, and specialty components — all linked to
            primary source references.

            **Structured Taxonomy**
            Components are classified using the **UNIFORMAT II** hierarchy (Major Group →
            Group → Element) augmented with NISTIR subcategory attributes: connection
            detail, material, size class, and additional descriptors as needed.
            """
        )

    with col2:
        st.markdown(
            """
            **Traceable to Source**
            Every data point is linked to a citable reference, and fragility models are linked to underlying source data, 
            supporting reproducibility, transparency, dynamic data reuse, and scalability.

            **Open & Actively Maintained**
            Hosted publicly on GitHub, with a defined contribution
            workflow for researchers wishing to add data or propose schema changes.
            """
        )

    st.markdown('---')

    st.markdown('### Database Architecture')
    st.markdown(
        """
        NED is a relational SQLite database with nine core tables and two bridge tables
        that link experimental observations and fragility models back to the components they characterize.
        Experimental data is stored as a hierarchy: a test program has specimens, each specimen is tested
        one or more times, and each test records one or more observations of damage.
        """
    )

    st.graphviz_chart(
        """
        digraph ERD {
            graph [rankdir=LR, fontname="Helvetica", fontsize=11, splines=spline, nodesep=0.35, ranksep=0.5, bgcolor="transparent"]
            node  [shape=box, fontname="Helvetica", fontsize=11, style=filled, fillcolor="#f5f7fa", color="#aab4c4", margin="0.3,0.15"]
            edge  [color="#6b7a8d", arrowsize=0.7]

            Reference
            Program
            Facility
            Component
            Specimen
            Test
            Observation
            FragilityModel
            FragilityCurve

            Reference      -> Program         [style=solid]
            Program        -> Specimen        [style=solid]
            Facility       -> Specimen        [style=solid]
            Component      -> Specimen        [style=solid]
            Specimen       -> Test            [style=solid]
            Test           -> Observation     [style=solid]
            Reference      -> FragilityModel  [style=solid]
            FragilityModel -> FragilityCurve  [style=solid]
            Component      -> FragilityModel  [style=dashed dir=both]
            Observation    -> FragilityModel  [style=dashed dir=both]
        }
        """,
        width='stretch',
    )
    st.caption('— solid arrow: one-to-many    · · · dashed arrow: many-to-many')

    st.markdown(
        """
        | Table | Description |
        |---|---|
        | **Component** | The central reference table. Each row is a unique nonstructural component subtype, classified by the four-level NISTIR hierarchy: Major Group → Group → Element → Subelement. |
        | **Reference** | Research publications from which data are drawn — experimental studies, reconnaissance reports, analytical studies, and literature reviews. Stores full citation metadata in CSL-JSON format. |
        | **Facility** | The laboratories and other sites where specimens were tested. |
        | **Program** | The body of tests documented by one Reference. |
        | **Specimen** | One physical installation of a component. Each record describes what was tested and how it was built. Subcategory attributes (`comp_detail`, `material`, `size_class`) allow a single component type to be subdivided without a new component record. Linked to one Program, one Component and one Facility. |
        | **Test** | One loading run of a Specimen, with its test type, loading protocol and peak amplitude. A specimen can be tested more than once. |
        | **Observation** | The damage observed at one point in a Test, with its EDP (metric, unit, and value) and damage state classification. The experiment tables in this app list one observation per row. |
        | **FragilityModel** | A fragility model for a specific component configuration. Stores the EDP metric and unit that the curves are expressed in, along with subcategory attributes, data source provenance (`contributor`, `source`), and an optional FEMA P-58 cross-reference. Linked to one Reference. |
        | **FragilityCurve** | Individual lognormal fragility curves within a FragilityModel. Each curve stores damage state rank, description, basis, number of observations, median, beta (lognormal dispersion), and mutually exclusive probability. |
        """
    )

    st.markdown(
        """
        **Bridge tables** handle the many-to-many relationships: a fragility model may be supported
        by multiple observations (`ObservationFragilityModelBridge`), and a component may be associated
        with multiple fragility models (`ComponentFragilityModelBridge`).

        The **Data dictionary** page describes the fields of these tables.
        """
    )

    st.markdown('---')

    st.markdown('### Using This App')
    st.markdown(
        """
        Use the **top navigation bar** to move between pages:

        - **Component database** — pick a component to see its tested specimens, the damage observed, and its fragility models.
        - **Compare fragilities** — plot two fragility models side by side.
        - **Data dictionary** — definitions and accepted values for every field.
        - **About NED** — this page; project overview and documentation.
        """
    )

    st.markdown('---')

    st.markdown('### Learn More')
    st.markdown(
        """
        NED was developed by the **[Earthquake Engineering Group](https://www.nist.gov/el/mssd/earthquake-engineering-group)** at the National Institute of Standards and Technology to 
        support data transparency, accessibility, and reuse in building seismic performance research and design. Major contributions 
        in the development of NED were made by Dustin Cook, Siamak Sattar, Jitendra Bhatta, Amanpreet Singh, Mohammed Eladly,  Ben Schafer, Adam Zsarnoczay, and Peter Morris.
        
        
        The full backend codebase — including the database schema, ingestion pipeline,
        and contribution guide — is publicly available on GitHub: **[usnistgov/NED on GitHub](https://github.com/usnistgov/NED)**
        """
    )
