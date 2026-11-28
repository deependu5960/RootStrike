import unittest
from rootstrike.tools.nmap import Nmap

class NmapAdapterTests(unittest.TestCase):
    def setUp(self): self.adapter=Nmap()
    def test_build_uses_argument_vector_and_xml_stdout(self):
        args=self.adapter.build({'target':'example.com','ports':'22,80'},'/usr/bin/nmap')
        self.assertEqual(args[0],'/usr/bin/nmap'); self.assertIn('--',args); self.assertIn('example.com',args); self.assertNotIsInstance(args,str)
    def test_rejects_invalid_target(self):
        with self.assertRaises(ValueError): self.adapter.build({'target':'--script=evil'},'nmap')
    def test_rejects_invalid_ports(self):
        with self.assertRaises(ValueError): self.adapter.build({'target':'example.com','ports':'1; rm -rf /'},'nmap')
        with self.assertRaises(ValueError): self.adapter.build({'target':'example.com','ports':'0'},'nmap')
        with self.assertRaises(ValueError): self.adapter.build({'target':'example.com','ports':'80-22'},'nmap')
    def test_parses_xml(self):
        result=self.adapter.parse('<nmaprun><host><address addr="127.0.0.1"/><ports><port protocol="tcp" portid="80"><state state="open"/><service name="http"/></port></ports></host></nmaprun>')
        self.assertEqual(result['hosts'][0]['ports'][0]['service'],'http')

if __name__=='__main__': unittest.main()
