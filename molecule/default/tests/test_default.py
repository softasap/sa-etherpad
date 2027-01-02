import os

import testinfra.utils.ansible_runner

testinfra_hosts = testinfra.utils.ansible_runner.AnsibleRunner(
    os.environ['MOLECULE_INVENTORY_FILE']).get_hosts('all')


def test_hosts_file(host):
    f = host.file('/etc/hosts')

    assert f.exists
    assert f.user == 'root'
    assert f.group == 'root'


def test_etherpad_layout(host):
    # the pinned release unpacks here with the role-managed settings
    assert host.file('/opt/etherpad').is_directory
    assert host.file('/opt/etherpad/etherpad-3.5.0/settings.json').exists
    assert host.file('/opt/etherpad/etherpad-3.5.0/var').is_directory


def test_etherpad_user(host):
    assert host.user('etherpad').exists


def test_etherpad_service_unit(host):
    if host.system_info.type == 'linux':
        manager = host.run('ps -p 1 -o comm=').stdout.strip()
        if manager == 'systemd':
            assert host.file('/etc/systemd/system/etherpad.service').exists
        elif manager == 'init':
            # OpenRC (alpine)
            assert host.file('/etc/init.d/etherpad').exists
