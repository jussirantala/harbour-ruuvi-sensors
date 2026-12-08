Name:       harbour-ruuvi-sensors
Summary:    All your Ruuvi sensors at a glance
Version:    0.1.0
Release:    1
Group:      Applications/Utilities
License:    PolyForm-Noncommercial-1.0.0
BuildArch:  noarch
URL:        https://github.com/jussirantala/harbour-ruuvi-sensors
Source0:    %{name}-%{version}.tar.gz
Requires:   sailfishsilica-qt5 >= 0.10.9
Requires:   libsailfishapp-launcher
Requires:   pyotherside-qml-plugin-python3-qt5 >= 1.4

%description
Shows every Ruuvi sensor of your Ruuvi Cloud account (RuuviTag and Ruuvi Air):
all measured values, a 24 hour graph, alerts and diagnostics.
Read-only; uses the Ruuvi Cloud User API.

%prep
%setup -q -n %{name}-%{version}

%build

%install
rm -rf %{buildroot}
install -d %{buildroot}%{_datadir}/%{name}/qml/pages %{buildroot}%{_datadir}/%{name}/qml/cover %{buildroot}%{_datadir}/%{name}/python
install -m 644 qml/%{name}.qml %{buildroot}%{_datadir}/%{name}/qml/
install -m 644 qml/pages/*.qml %{buildroot}%{_datadir}/%{name}/qml/pages/
install -m 644 qml/cover/*.qml %{buildroot}%{_datadir}/%{name}/qml/cover/
for f in backend cards client decode; do
  install -m 644 python/$f.py %{buildroot}%{_datadir}/%{name}/python/
done
install -D -m 644 %{name}.desktop %{buildroot}%{_datadir}/applications/%{name}.desktop
for s in 86 108 128 172; do
  install -D -m 644 icons/${s}x${s}/%{name}.png %{buildroot}%{_datadir}/icons/hicolor/${s}x${s}/apps/%{name}.png
done

%files
%defattr(-,root,root,-)
%{_datadir}/%{name}
%{_datadir}/applications/%{name}.desktop
%{_datadir}/icons/hicolor/*/apps/%{name}.png
