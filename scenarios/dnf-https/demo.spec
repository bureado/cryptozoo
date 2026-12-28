Name: cryptozoo-demo
Version: 1
Release: 1
Summary: Synthetic CryptoZoo fixture
License: Apache-2.0
BuildArch: noarch

%description
A single text file without scripts or dependencies.

%install
mkdir -p %{buildroot}/usr/share/cryptozoo
echo fixture > %{buildroot}/usr/share/cryptozoo/demo

%files
/usr/share/cryptozoo/demo
