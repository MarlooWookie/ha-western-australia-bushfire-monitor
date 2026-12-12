# Third-party notices

The MIT licence covers this software and its synthetic fixtures, not the data it retrieves or its dependencies' separately licensed code.

## Emergency WA / DFES

Data is obtained from designated [Emergency WA feeds](https://www.emergency.wa.gov.au/about). The site's copyright policy describes CC BY-ND 4.0 for specified material, with exclusions including government logos, third-party content and other identified material. Preserve accompanying notices and review the applicable policy before redistributing originals, excerpts, normalized data or exports. The repository distributes no captured live warning content and no provider logos.

Attribution used in the product:

© State of Western Australia acting through the Department of Fire and Emergency Services. For current information go to www.emergency.wa.gov.au.

This community software is not affiliated with, endorsed by or a replacement for DFES, Emergency WA or Home Assistant.

## Bureau of Meteorology

Optional research collection uses the Bureau's public `IDW60801` 72-hour station observation JSON product. Access and use remain subject to the [Bureau copyright notice](https://www.bom.gov.au/other/copyright.shtml) and [Anonymous FTP/data service guidance](https://www.bom.gov.au/catalogue/data-feeds.shtml). These products are described as free for personal or organisational, non-commercial use; redistribution restrictions still apply. The repository includes only a synthetic format fixture and no captured BOM observations.

The add-on preserves the station/product identifiers and records the source in exports. It is not affiliated with or endorsed by the Bureau, and real-time observations may have limited quality control.

## Dependencies

- Python: Python Software Foundation licence; [Python licensing](https://docs.python.org/3/license.html).
- defusedxml 0.7.1: Python Software Foundation licence; [project](https://github.com/tiran/defusedxml).
- paho-mqtt 2.1.0: EPL-2.0 or EDL-1.0; [project](https://github.com/eclipse-paho/paho.mqtt.python).
- websockets 15.0.1: BSD-3-Clause; [project](https://github.com/python-websockets/websockets).
- Jinja2 3.1.6 (tests only): BSD-3-Clause; [project](https://github.com/pallets/jinja).
- Docker base: official Python Alpine image; component licences remain applicable in the image.

Development tools and optional test containers retain their own licences. Weather Chaser and DataQuoll data are not bundled or collected by this release.

## Observed-format regression fixtures

`ratings_observed_2026_12_06.xml` and `cap_expiry_observed_2026_12_06.xml` are minimized regression examples derived from the designated feeds retrieved on 6 December 2026. They retain factual district/rating/date mappings or timestamp relationships and the XML/HTML structure needed to reproduce parsing. Bulletin advice, contact prose, locations and real CAP identifiers are removed; CAP identifiers/sender are synthetic. These are test examples, not current bulletins. Provider-derived data is excluded from the software MIT licence; the DFES attribution above applies. The full original responses are not distributed.
