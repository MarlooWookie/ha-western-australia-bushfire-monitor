# Area name catalogue

The setup page includes a local name catalogue so selection works immediately, even before the first feed request. It is a list of names, **not geographic boundaries**. It cannot automatically identify which district or council contains a coordinate.

Checked on 5 December 2026:

- **49 fire weather districts**: distinct names in the previously validated Emergency WA fire-danger-ratings RSS capture. See [feed evidence](FEED_VALIDATION.md). No extra feed requests were made to build the picker.
- **139 councils**: the 2026 Western Australian Government [Schedule 1 council list](https://www.wa.gov.au/government/publications/local-government-chief-executive-officers-and-elected-council-members-determination-no-1-of-2026-effect-1-july-2026), including Christmas Island and Cocos (Keeling) Islands. Names were converted from “Name Shire/City/Town” to “Shire/City/Town of Name”.
- The government schedule still labelled Kalamunda as a shire. The catalogue uses **City of Kalamunda**, checked against the [2026 WALGA directory](https://walga.asn.au/awcontent/Web/Documents/Advocacy/The-Western-Australian-Local-Government-Directory.pdf). Derby/West Kimberley uses the slash spelling; the matcher normalizes hyphens, slashes and whitespace without fuzzy name matching.

The UI also includes names from the latest stored ratings/bans and from existing selections. A changed feed name can therefore appear without a new release. Opening or searching the page makes no provider request. Catalogue membership alone does not imply that an area currently has a published rating or fire-ban declaration.

Maintain the catalogue when boundaries or local government names change. Consult [Emergency WA](https://www.emergency.wa.gov.au/) to verify the appropriate areas for a site. The file `areas.json` stores the checked date and source URLs; no warning prose or government logos are included.
