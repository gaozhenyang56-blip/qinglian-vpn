"""Optional startup probe bypass must not bypass native startup or quota checks."""
from pathlib import Path
import itertools,sys,tempfile,threading,unittest
from unittest.mock import MagicMock,patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
import client

class ConnectionCheckTests(unittest.TestCase):
    def exercise(self,skip=False,tun=False,accelerated=False,probe_error=False,post_tun_error=False,quota=1024,core_error=False,profile_error=None,tun_error=False):
        events=[];api=MagicMock();api.config={'url':'https://203.0.113.1/api/v1/profile'};api.account={}
        profile={'ready':True,'revision':1,'node':{'protocol':'vmess','add':'203.0.113.1'},'labHy2':False,'acceleration':{'revision':1,'node':{'protocol':'hysteria2','add':'203.0.113.1','port':443,'auth':'fixture'}}}
        def current(path,*args,**kwargs):
            if path=='profile':
                if profile_error:raise profile_error
                return profile
            if path=='quota':return {'remainingBytes':quota}
            raise AssertionError('Unexpected API path')
        api.current.side_effect=current
        if probe_error:api.verify_proxy.side_effect=TimeoutError('fixture timeout')
        elif post_tun_error:api.verify_proxy.side_effect=[None,TimeoutError('fixture timeout')]
        with patch.object(client.common.ProxySettings,'__init__',return_value=None):c=client.Connection(api,lambda *_:None)
        c.skip_connection_check=skip;c.tun_requested=tun;c.mode='hy2' if accelerated else 'compat';c.proxy=MagicMock()
        real_cancel=threading.Event();c.cancel=MagicMock();c.cancel.is_set.side_effect=real_cancel.is_set;c.cancel.set.side_effect=real_cancel.set;c.cancel.wait.side_effect=lambda *_:real_cancel.is_set()
        def notify(event,value):
            events.append((event,value))
            if event=='quota' and quota>0:real_cancel.set()
        c.notify=notify
        helper=MagicMock(browser_direct=False);helper.poll.return_value=None
        process=MagicMock();process.poll.return_value=None
        with tempfile.TemporaryDirectory() as d,patch.object(client.common,'STATE',Path(d)),patch.object(client.common,'port_free'),patch.object(client.common,'v2_config',return_value={}),patch.object(client.common,'spawn',return_value=process),patch.object(client.common,'wait_port',side_effect=RuntimeError('core unavailable') if core_error else None) as ready,patch.object(client.platform,'stop_process'),patch.object(client,'startup_tun',return_value=helper,side_effect=client.StartupError('S-TUN-AUTH') if tun_error else None) as start_tun,patch('tun_ipc.TunSession'),patch.object(client.common.time,'monotonic',side_effect=lambda:next(self.clock)):
            self.clock=itertools.count(100,20)
            c.run(accelerated,False,True,False)
        return api,c,events,ready,start_tun
    def test_default_probe_still_rejects_timeout(self):
        api,c,events,ready,tun=self.exercise(probe_error=True)
        api.verify_proxy.assert_called_once();c.proxy.enable.assert_not_called()
        self.assertFalse(any(e=='connected' for e,v in events));self.assertTrue(any(e=='error' and 'C-TIMEOUT' in v for e,v in events))
    def test_skip_probe_for_both_channels_and_tun_preserves_readiness_and_lease(self):
        for accelerated in (False,True):
            for tun in (False,True):
                with self.subTest(accelerated=accelerated,tun=tun):
                    api,c,events,ready,start_tun=self.exercise(skip=True,tun=tun,accelerated=accelerated,probe_error=True)
                    api.verify_proxy.assert_not_called();self.assertGreaterEqual(ready.call_count,1);c.proxy.enable.assert_called_once()
                    self.assertEqual(start_tun.call_count,int(tun));self.assertIn('quota',[call.args[0] for call in api.current.call_args_list])
                    labels=[v for e,v in events if e=='connected'];self.assertEqual(len(labels),1);self.assertIn('未验证链路',labels[0]);self.assertFalse(c.connected)
    def test_default_post_tun_probe_still_rejects_timeout(self):
        api,c,events,ready,tun=self.exercise(tun=True,post_tun_error=True)
        self.assertEqual(api.verify_proxy.call_count,2);tun.assert_called_once()
        self.assertFalse(any(e=='connected' for e,v in events));self.assertTrue(any(e=='error' and 'C-TIMEOUT' in v for e,v in events))
    def test_skip_never_hides_core_or_control_certificate_failure(self):
        errors=[dict(core_error=True),dict(profile_error=client.common.urllib.error.URLError(client.common.ssl.SSLCertVerificationError('fixture')))]
        for error in errors:
            with self.subTest(error=tuple(error)):
                api,c,events,ready,tun=self.exercise(skip=True,**error)
                self.assertFalse(any(e=='connected' for e,v in events));c.proxy.enable.assert_not_called();api.verify_proxy.assert_not_called();self.assertTrue(any(e=='error' for e,v in events))
    def test_skipped_probe_does_not_bypass_tun_authorization(self):
        api,c,events,ready,tun=self.exercise(skip=True,tun=True,tun_error=True)
        tun.assert_called_once();api.verify_proxy.assert_not_called()
        self.assertFalse(any(e=='connected' for e,v in events));self.assertTrue(any(e=='error' and 'S-TUN-AUTH' in v for e,v in events))
    def test_skipped_probe_keeps_quota_enforcement(self):
        api,c,events,ready,tun=self.exercise(skip=True,quota=0)
        self.assertTrue(any(e=='connected' for e,v in events));self.assertTrue(any(e=='error' and 'S-RUNNING' in v for e,v in events));self.assertFalse(c.connected)
    def test_cancel_is_not_ignored_by_skip(self):
        with patch.object(client.common.ProxySettings,'__init__',return_value=None):c=client.Connection(MagicMock(),MagicMock())
        c.skip_connection_check=True;c.cancel.set()
        with self.assertRaises(client.common.ProbeCancelled):c.verify_connection(False)
        c.api.verify_proxy.assert_not_called()
    def test_option_is_default_off_and_frozen_until_next_start(self):
        with patch.object(client.common.ProxySettings,'__init__',return_value=None):c=client.Connection(MagicMock(),MagicMock())
        with patch.object(client.common.Connection,'start'),patch.object(client.platform,'ProxySettings'):
            c.start(skip_connection_check=True);self.assertTrue(c.skip_connection_check)
            c.thread=MagicMock();c.thread.is_alive.return_value=True
            with self.assertRaises(RuntimeError):c.start(skip_connection_check=False)
            self.assertTrue(c.skip_connection_check)
            c.thread=None;c.start();self.assertFalse(c.skip_connection_check)

if __name__=='__main__':unittest.main()
