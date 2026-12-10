# Credits

## Excalidraw libraries (`references/libraries/`)

Every `.excalidrawlib` here is a copy or a subset of a library published in the
Excalidraw community collection: <https://github.com/excalidraw/excalidraw-libraries>
(browsable at <https://libraries.excalidraw.com>). That collection is released under
the MIT License, Copyright (c) 2020 Excalidraw. Each library was drawn by the
community author named in the collection's `libraries.json`; the source path in the
table below (`<author>/<library>`) links back to the original and its author.

| alias | file | items | source library (`libraries/<path>.excalidrawlib`) | changes |
|---|---|---|---|---|
| `it` | `it-icons.excalidrawlib` | 30 | `mateuszbaransanok/it-icons` (IT icons) | kept the 28 IT icons plus Message and Timer; dropped the other BPMN symbols |
| `sd` | `system-design.excalidrawlib` | 24 | `rohanp/system-design` (System Design Components) | v1 to v2, items given names |
| `aws` | `aws.excalidrawlib` | 70 | `childishgirl/aws-architecture-icons` (AWS Architecture Icons) | 70 core services out of 249 |
| `gcp` | `gcp.excalidrawlib` | 35 | `mguidoti/google-icons` (Google Icons) | 35 core services |
| `azure` | `azure.excalidrawlib` | 19 | `youritjang/azure-cloud-services` (Azure cloud services icons) | none |
| `k8s` | `kubernetes.excalidrawlib` | 19 | `lowess/kubernetes-icons-set` (Kubernetes Icons Set) | none |
| `sw` | `software-logos.excalidrawlib` | 18 | `drwnio/drwnio` (Software Logos) | v1 to v2, items given names, legacy `draw` elements stored as `line` |
| `data` | `data-platform.excalidrawlib` | 33 | `chuqbach/data-platform` (Data Platform) | none |
| `net` | `network.excalidrawlib` | 10 | `dwelle/network-topology-icons` (Network topology icons) | none |
| `c4` | `c4.excalidrawlib` | 10 | `dmitry-burnyshev/c4-architecture` (C4 Architecture) | none |
| `people` | `people-security.excalidrawlib` | 31 | `infamousjoeg/cyberark` | subset: people, devices and security items |
| `pose` | `people-poses.excalidrawlib` | 11 | `moochin/simple-characters` (Simple Characters) | subset: 11 stick-figure poses |

All files were also compacted: coordinates rounded to 0.01 px, nested group ids
shortened, element links cleared. Shapes, colors, fills and roughness are unchanged.

## Brand logos (`references/logos/`)

The single-color SVGs come from Simple Icons, <https://simpleicons.org>
(<https://github.com/simple-icons/simple-icons>), released under CC0 1.0. The ones
added with this icon set are from version 16.40.0. Titles and brand colors in
`logos.json` come from the Simple Icons data file (`data/simple-icons.json`). A few
colors that were already chosen for the earlier logos were kept.

`aws.svg` and `dynamodb.svg` are older multi-color 128x128 SVGs in the Devicon
format (<https://devicon.dev>, MIT). Confirm their source before redistributing them.

## Trademarks

Vendor logos and product icons (for example AWS, Google Cloud, Azure, Kubernetes,
Kafka, Docker and the other brands in `references/logos/` and in the `aws`, `gcp`,
`azure`, `k8s`, `sw` and `data` libraries) are trademarks of their owners. They are
included only to identify those products in diagrams. Their inclusion does not
imply endorsement. The licenses above cover the drawings and SVG files, not the
trademarks themselves.
