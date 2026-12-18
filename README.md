# Decky-OpenRGB

A [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader) plugin for controlling RGB lighting through [OpenRGB](https://openrgb.org/).

Decky-OpenRGB connects to an OpenRGB SDK server and allows you to control connected RGB devices directly from the Steam interface.

## Features

- Detect and list connected RGB devices.
- Enable and disable RGB lighting.
- Adjust device colors using HSV sliders.
- Save and restore device color settings.

## Requirements

- [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader)
- [OpenRGB](https://openrgb.org/) running with SDK server enabled.

## Installing

1. Download the latest ```Decky-OpenRGB.zip``` from the Releases page.
2. Open the Quick Access Menu (QAM) and navigate to Decky.
3. Open Decky Settings (gear icon).
4. Under General, enable Developer Mode.
5. Navigate to the Developer tab.
6. Select Install Plugin from ZIP File.
7. Browse to and select the downloaded ```Decky-OpenRGB.zip```.

## Acknowledgements

This project uses **[openrgb-python](https://github.com/jath03/openrgb-python)** for communication with the OpenRGB SDK and RGB device management.

Special thanks to the OpenRGB project and its contributors.

## TODO

- [x] Configure colors per zone.
- [x] Configure colors per individual LED.
- [ ] Add support for OpenRGB effects.
- [x] Add support for profile management.

## License

See the project license for details.
