Name:       harbour-ruuvi-sensors
Summary:    All your Ruuvi sensors at a glance
Version:    0.2.0
Release:    1
Group:      Applications/Utilities
License:    PolyForm-Noncommercial-1.0.0
BuildArch:  noarch
URL:        https://github.com/jussirantala/harbour-ruuvi-sensors
Source0:    %{name}-%{version}.tar.gz
Requires:   sailfishsilica-qt5 >= 0.10.9
Requires:   libsailfishapp-launcher
Requires:   pyotherside-qml-plugin-python3-qt5 >= 1.4
BuildRequires: qt5-qttools-linguist

%description
See every Ruuvi sensor of your Ruuvi Cloud account on one card: chosen
value over 24 h / 7 d, temperature, humidity, pressure, air quality and
more, offline when the network drops, refreshed in the background every
five minutes. Sign in with your Ruuvi account or paste an access token.

%prep
%setup -q -n %{name}-%{version}

%build
# Compiled translations; sailfish-qml (libsailfishapp) loads
# /usr/share/%{name}/translations/%{name}-<locale>.qm for the system locale.
lrelease -silent translations/%{name}-fi.ts -qm translations/%{name}-fi.qm

%install
rm -rf %{buildroot}
install -d %{buildroot}%{_datadir}/%{name}/qml/pages %{buildroot}%{_datadir}/%{name}/qml/cover \
           %{buildroot}%{_datadir}/%{name}/python
install -m 644 qml/harbour-ruuvi-sensors.qml %{buildroot}%{_datadir}/%{name}/qml/
install -m 644 qml/pages/*.qml %{buildroot}%{_datadir}/%{name}/qml/pages/
install -m 644 qml/cover/*.qml %{buildroot}%{_datadir}/%{name}/qml/cover/
install -m 644 python/backend.py %{buildroot}%{_datadir}/%{name}/python/
install -m 644 python/cards.py %{buildroot}%{_datadir}/%{name}/python/
install -m 644 python/client.py %{buildroot}%{_datadir}/%{name}/python/
install -m 644 python/decode.py %{buildroot}%{_datadir}/%{name}/python/
install -D -m 644 translations/%{name}-fi.qm %{buildroot}%{_datadir}/%{name}/translations/%{name}-fi.qm
install -D -m 644 harbour-ruuvi-sensors.desktop %{buildroot}%{_datadir}/applications/%{name}.desktop
for s in 86 108 128 172; do
  install -D -m 644 icons/${s}x${s}/%{name}.png %{buildroot}%{_datadir}/icons/hicolor/${s}x${s}/apps/%{name}.png
done

%files
%defattr(-,root,root,-)
%{_datadir}/%{name}
%{_datadir}/applications/%{name}.desktop
%{_datadir}/icons/hicolor/*/apps/%{name}.png
