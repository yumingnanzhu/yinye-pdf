"""No sockets, accelerators, browsers or models. Exercise the complete two-step protocol on disposable data."""
from __future__ import annotations
import ast,hashlib,json,math,re,sys,tempfile,time,unittest,shutil,types
from pathlib import Path
from unittest.mock import patch,Mock
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'engine'))
import cloud_plan,cloud_job,project,server,export
from scan import store,read,digest,fitz
from colab_link import spec,bridge
project.isolate()
UID='ef00112233445566'
def sha(obj):return hashlib.sha256(spec.encoded(obj)).hexdigest()
def item(i,s,y=100,role='body'):
    box=[52,y,895,y+84]
    return dict(id=i,src=s,b=box,em=34,lines=[box],ids=[i-1],conf=.99,role=role,indent=False,align='left')
def page(*blocks):
    return dict(size=[1050,1470],base=34,mode='small',method='扫描识别',photos=[],preserved=[],blocks=list(blocks),raw_count=len(blocks))
def tmp_root():
    (ROOT/'tmp').mkdir(exist_ok=True)
    return tempfile.TemporaryDirectory(dir=ROOT/'tmp')
class Preview(unittest.TestCase):
    def setUp(self):
        tmp=tmp_root();self.addCleanup(tmp.cleanup)
        d=Path(tmp.name);self.w=w=d/'data'/UID
        w.mkdir(parents=True)
        pdf=w/'original.pdf'
        with fitz.open()as doc:
            a=doc.new_page(width=300,height=420);a.insert_text((16,43),'It was raining in the city.')
            doc.new_page(width=300,height=420)
            a=doc.new_page(width=300,height=420);a.insert_text((16,43),'Last paragraph.')
            doc.save(pdf)
        store(w/'project.json',dict(name='private sample.pdf',id=UID,source=str(pdf.relative_to(ROOT)),out='approved.pdf',
            pages=3,sha=digest(pdf),size=pdf.stat().st_size,created=time.time()))
        store(w/'frames/001.json',page(item(1,'It was raining in the city.')))
        store(w/'frames/002.json',page())
        store(w/'frames/003.json',page(item(1,'Last paragraph.')))
        store(w/'quality.json',dict(enhance=True))
        for obj,key,value in [(project,'OUTPUT',d/'out'),(export,'OUTPUT',d/'out'),(server,'OUTPUT',d/'out'),
                              (project,'CACHE',d/'data'),(server,'CACHE',d/'data'),(bridge,'ROOT',d),
                              (server,'current',None),(cloud_plan.mt.Model,'start',Mock(side_effect=AssertionError('local inference'))),
                              (spec,'install',lambda:Path('already-present'))]:
            ctx=patch.object(obj,key,value);ctx.start();self.addCleanup(ctx.stop)
        self.client=server.app.test_client()
        self.base='http://127.0.0.1:'+str(server.port)
        self.headers={'Origin':self.base,'X-Yinye':server.token}
        self.client.get('/',base_url=self.base)
    def call(self,route,data=None,headers=None):
        url='/api/'+UID+'/'+route
        if data is None:return self.client.get(url,base_url=self.base)
        return self.client.post(url,json=data,headers=self.headers if headers is None else headers,base_url=self.base)
    def prep(self):
        self.assertEqual(cloud_job.run(self.w,'small','prepare',cached_only=True),0)
        res=self.call('colab-preview')
        self.assertEqual(res.status_code,200)
        return res.get_json()
    def request(self,data):
        return dict(action='confirm-colab',preview=data['preview'],token=data['token'],model=data['model'],units=1,confirmed=True)
    def test_verified_editions_are_read_only_and_bound_to_source(self):
        w=self.w
        root=w.parents[1];info=read(w/'project.json')
        dest=root/'output'/'模型对照';dest.mkdir(parents=True)
        other=dest/'临时稿 · 测试.pdf';shutil.copyfile(w/'original.pdf',other)
        original=digest(other)
        rec=dict(source=info['sha'],pages=3,automatic=dict(name=other.name,sha=original),
                 generic=dict(name='../临时稿.pdf',sha=original))
        def load(url):
            return self.client.get('/api/'+UID+'/'+url,base_url=self.base,headers=self.headers)
        with patch.object(project,'ROOT',root),patch('subprocess.Popen',side_effect=AssertionError('no processes')):
            store(w/'comparisons.json',rec)
            v=original[:16]
            self.assertEqual(project.summary(w)['comparisons'],{'automatic':v})
            url='page/3?kind=automatic&version='+v
            with load(url)as answer:
                self.assertEqual(answer.status_code,200)
                self.assertEqual(answer.mimetype,'image/jpeg')
                self.assertGreater(len(answer.data),1000)
            with load('compare/automatic?version='+v)as response:
                self.assertEqual(response.mimetype,'application/pdf')
                self.assertEqual(hashlib.sha256(response.data).hexdigest(),original)
            for bad in ['compare/automatic','compare/automatic?version=old','compare/generic?version='+v,
                        'compare/unknown?version='+v,url.replace('page/3','page/4')]:
                self.assertEqual(load(bad).status_code,404)
            for key,value in [('source','0'*64),('pages',2)]:
                store(w/'comparisons.json',{**rec,key:value})
                self.assertFalse(project.comparisons(w))
                self.assertEqual(load(url).status_code,404)
            store(w/'comparisons.json',rec)
            other.write_bytes(other.read_bytes()+b'\n% changed')
            self.assertEqual(load(url).status_code,404)
            self.assertEqual(digest(w/'original.pdf'),original)
            self.assertFalse((w/'edits').exists())

    def test_reader_search_text_only_and_pagination(self):
        w=self.w
        self.assertEqual(self.call('find',{'q':'the'}).status_code,400)
        project.OUTPUT.mkdir(exist_ok=True)
        shutil.copy(w/'original.pdf',project.output(w))
        f=page(*(dict(item(k,'Maple   Park: Straße ’'+str(k)),zh='枫林 公园第'+str(k)+'号') for k in range(1,25)))
        store(w/'print/001.json',f)
        store(w/'print/002.json',page())
        store(w/'print/003.json',page(dict(item(1,'Maple Park'),retain=True,zh='隐藏译文')))
        with patch('subprocess.Popen',side_effect=AssertionError('external process')),patch.object(
                server,'load_draft',side_effect=AssertionError('raster must not be needed')):
            self.assertEqual(self.call('find',{'q':'park'},headers={}).status_code,403)
            for data in ({'q':''},{'q':[]},{'q':'a'*121},{'q':'p','scope':'any'},{'q':'p','part':-1},{'q':'p','part':True}):
                self.assertEqual(self.call('find',data).status_code,400)
            a=self.call('find',dict(q='ｍａｐｌｅ park')).get_json()
            self.assertEqual((a['total'],a['pages'],a['parts'],len(a['matches'])),(25,2,2,20))
            self.assertEqual(a['matches'][0]['src'][1],'Maple   Park')
            b=self.call('find',dict(q='PARK',part=1)).get_json()
            self.assertEqual(len(b['matches']),5)
            self.assertEqual(b['matches'][-1]['page'],3)
            self.assertEqual(self.call('find',dict(q='隐藏译文')).get_json()['total'],0)
            self.assertEqual(self.call('find',dict(q='枫林公园',scope='src')).get_json()['total'],0)
            c=self.call('find',dict(q='枫林公园',scope='zh')).get_json()
            self.assertEqual(c['total'],24);self.assertEqual(c['matches'][0]['zh'][1],'枫林 公园')
            d=self.call('find',dict(q="strasse '1")).get_json()
            self.assertEqual(d['matches'][0]['src'][1],'Straße ’1')
            self.assertNotIn('approved.pdf',str(d))
            f['blocks'][0]['zh']='查找新版本'
            store(w/'print/001.json',f)
            self.assertEqual(self.call('find',dict(q='新版本')).get_json()['total'],1)
            (w/'print/002.json').unlink()
            self.assertIn('第 2 页',self.call('find',{'q':'park'}).get_json()['error'])
    def test_name_reference_survives_reader_and_retires_after_edit(self):
        w=self.w
        project.OUTPUT.mkdir(exist_ok=True)
        shutil.copy(w/'original.pdf',project.output(w))
        store(w/'quality.json',dict(enhance=False))
        pairs=[('Elisa Cole joined us.','伊丽莎·科尔加入了我们。'),
               ('Cole sang for two hours.','科尔唱了两小时。'),
               ('We thanked Cole.','我们感谢科尔。'),
               ('Cole took a bow.','寇尔鞠了个躬。')]
        frame=page(*(dict(item(i,s,y=120*i),zh=t,flags=[]) for i,(s,t) in enumerate(pairs,1)))
        store(w/'zh/001.json',frame)
        with patch('subprocess.Popen',side_effect=AssertionError('external process')):
            archival=export.edition_frame(w,1,settings=dict(enhance=False,editorial_cues=False))
            self.assertNotIn('variants',archival['blocks'][3])
            clean=export.edition_frame(w,1)
            store(w/'print/001.json',clean)
            b=self.call('blocks/1').get_json()['blocks'][3]
            self.assertEqual(b['zh'],pairs[-1][1])
            self.assertIn('同页人名待核',b['flags'])
            self.assertEqual(b['variants'],[dict(block=1,kind='name',src='Cole',form='科尔')])
            self.assertEqual(self.call('blocks/1',dict(id=4,zh='科尔鞠了个躬。',align='left')).status_code,200)
            self.assertNotIn('variants',export.edition_frame(w,1)['blocks'][3])
            self.assertEqual(self.call('blocks/1',dict(id=4,action='reset')).status_code,200)
            self.assertEqual(export.edition_frame(w,1)['blocks'][3]['variants'],b['variants'])

    def test_page_evidence_and_numbers_survive_import_and_edit(self):
        w=self.w
        project.OUTPUT.mkdir(exist_ok=True)
        shutil.copy(w/'original.pdf',project.output(w))
        store(w/'quality.json',dict(enhance=False))
        frame=page(
            dict(item(1,'THE NEW YORK TIMES, MONDAY',30,'running'),zh='纽约时报 星期一',flags=[]),
            dict(item(2,'The Times interviewed him.',160),zh='《泰晤士报》采访了他。',flags=[]),
            dict(item(3,'The shares gained 17.05 in one day.',290),zh='股价一天上涨17.05%。',flags=[]))
        store(w/'zh/001.json',frame)
        with patch('subprocess.Popen',side_effect=AssertionError('external process')):
            archived=export.edition_frame(w,1,settings=dict(enhance=False,editorial_cues=False))
            current=export.edition_frame(w,1)
            self.assertEqual([b['zh']for b in archived['blocks']],[b['zh']for b in current['blocks']])
            self.assertFalse(any('百分号'in t or '页眉'in t for b in archived['blocks']for t in b['flags']))
            store(w/'print/001.json',current)
            _,name,value=self.call('blocks/1').get_json()['blocks']
            self.assertIn('报刊简称与页眉可能不符',name['flags'])
            self.assertEqual(name['variants'],[dict(block=1,kind='publication',src='The Times',form='纽约时报')])
            self.assertIn('17.05 的百分号在原文中未找到',value['flags'])
            for i,t in [(2,'本报采访了他。'),(3,'股价一天上涨17.05。')]:
                self.assertEqual(self.call('blocks/1',dict(id=i,zh=t,align='left')).status_code,200)
            _,name,value=export.edition_frame(w,1)['blocks']
            self.assertNotIn('variants',name)
            self.assertEqual(name['flags']+value['flags'],[])
            self.assertEqual(read(w/'zh/001.json'),frame)

    def test_find_draft_and_reset_without_model(self):
        w=self.w
        project.OUTPUT.mkdir(exist_ok=True)
        shutil.copy(w/'original.pdf',project.output(w))
        store(w/'quality.json',dict(enhance=False))
        f=page(dict(item(1,'Original text'),zh='首次翻译',flags=[]))
        store(w/'zh/001.json',f);store(w/'print/001.json',f)
        for k in (2,3):store(w/'print'/f'{k:03}.json',page())
        with patch('subprocess.Popen',side_effect=AssertionError('external process')),patch.object(
                server,'load_draft',side_effect=AssertionError('no rendering')):
            def search(q):return self.call('find',dict(q=q)).get_json()
            self.assertFalse(search('首次')['dirty'])
            patch1=dict(id=1,zh='校订译文',transcript='“Quoted”',align='left')
            self.assertEqual(self.call('blocks/1',patch1).status_code,200)
            self.assertTrue(search('校订')['dirty'])
            self.assertEqual(search('首次')['total'],0)
            self.assertEqual(search('"quoted"')['matches'][0]['src'][1],'“Quoted”')
            self.assertEqual(self.call('blocks/1',dict(id=1,action='reset')).status_code,200)
            self.assertEqual(search('首次')['total'],1)
            self.assertEqual(search('校订')['total'],0)
            box=dict(id=0,zh='手工补入的日期',transcript='Date',align='center',b=[45,380,150,420])
            self.assertEqual(self.call('blocks/1',box).status_code,200)
            self.assertEqual(search('日期')['matches'][0]['b'],box['b'])
    def test_received_only(self):
        with patch('subprocess.Popen',side_effect=AssertionError('external process')):
            a=self.prep()
            self.assertEqual(a['size'],2)
            self.assertEqual([r['page'] for r in a['pending']],[1,3])
            self.assertTrue(all(set(r['row'])=={'id','src','context','role'}for r in a['pending']))
            self.assertNotIn('private sample',json.dumps(a))
            self.assertNotIn('phot',json.dumps(a))
            self.assertEqual(a['preview'],sha([x['row'] for x in a['pending']]))
    def test_preview_requires_auth_and_match(self):
        self.assertEqual(self.call('colab-preview').status_code,400)
        a=self.prep()
        self.assertEqual(self.call('run',self.request(a),{}).status_code,403)
        self.assertEqual(self.call('run',self.request(a),dict(self.headers,Origin='https://example.test')).status_code,403)
        for invalid in [dict(confirmed=False),dict(units=-1),dict(units=16),dict(units=True),dict(model='other'),
                        dict(units='1'),dict(units=0),dict(token='../'),dict(preview='0'*64),dict(action='send')]:
            r=self.call('run',dict(self.request(a),**invalid))
            self.assertEqual(r.status_code,400,invalid)
        self.assertEqual(project.status(self.w)['state'],'preview')
    def test_fresh_confirm_command(self):
        a=self.prep()
        with patch('subprocess.Popen')as mock:
            r=self.call('run',self.request(a))
            self.assertEqual(r.status_code,200)
            cmd=mock.call_args.args[0]
            self.assertIn('confirm',cmd)
            self.assertIn(a['preview'],cmd)
            self.assertNotIn(a['pending'][0]['row']['src'],str(cmd))
            self.assertTrue(any(t.endswith('cloud_job.py')for t in cmd))
    def test_resume_is_never_confirmation(self):
        project.write_status(self.w,'paused','已暂停',provider='colab')
        with patch('subprocess.Popen')as mock:
            self.assertEqual(self.call('run',{'action':'resume'}).status_code,200)
            cmd=mock.call_args.args[0]
            self.assertIn('prepare',cmd);self.assertNotIn('confirm',cmd)
    def test_duplicate_ocr_indices_block_cloud_before_submission(self):
        fr=read(self.w/'frames/003.json')
        fr['preserved']=[[0,'图片与图表']]
        store(self.w/'frames/003.json',fr)
        with patch.object(bridge,'connect',side_effect=AssertionError('no network')):
            with self.assertRaisesRegex(ValueError,'第 3 页识别记录'):
                cloud_plan.prepare(self.w,cached_only=True)
        self.assertFalse((self.w/'colab/plan.json').exists())
    def test_pending_revalidated(self):
        a=self.prep()
        path=self.w/'colab'/a['token']/'results.json'
        spec.checkpoint(path,a['token'],{1:'城里下着雨。'})
        self.assertEqual(self.call('run',self.request(a)).status_code,400)
        b=self.prep()
        self.assertEqual(b['completed'],1)
        self.assertEqual([z['row']['id']for z in b['pending']],[2])
        self.assertNotEqual(a['preview'],b['preview'])
        job=bridge.Job(UID,a['token'],1,0,b['preview'])
        self.assertEqual(job.pending,[x['row']for x in b['pending']])
        with self.assertRaises(ValueError):bridge.Job(UID,a['token'],1,0,a['preview'])
    def test_only_exact_previous_inputs_are_reused(self):
        with patch('subprocess.Popen',side_effect=AssertionError('external process')):
            a=self.prep();old=self.w/'colab'/a['token']/'results.json'
            spec.checkpoint(old,a['token'],{1:'城里在下雨。',2:'最后一段。'})
            # A new block precedes the two cached segments. IDs have moved.
            store(self.w/'frames/001.json',page(item(1,'A new heading',y=0,role='title'),item(2,'It was raining in the city.',y=450)))
            b=self.prep()
            self.assertNotEqual(a['token'],b['token'])
            self.assertEqual((b['completed'],b['reused']),(2,2))
            self.assertEqual([r['row']['src']for r in b['pending']],['A new heading'])
            self.assertEqual(cloud_plan.current(self.w)[-1],{2:'城里在下雨。',3:'最后一段。'})
            self.assertEqual(self.call('run',self.request(a)).status_code,400)
            self.assertEqual(self.prep()['reused'],0)
            # An unchanged surface string in a new context must be translated again.
            row=dict(id=1,role='body',src='Bank',context='River')
            for change in [dict(context='Savings'),dict(role='title'),dict(src='Banks')]:
                self.assertFalse(cloud_plan.compatible_answers([{**row,**change}],[row],{1:'河岸'}))
    def test_stale_model_or_source_never_seeds_a_new_preview(self):
        a=self.prep();parent=self.w/'colab'/a['token']
        spec.checkpoint(parent/'results.json',a['token'],{1:'城里下着雨。'})
        store(self.w/'frames/003.json',page(item(1,'Different sentence.')))
        with patch.object(spec,'PROTOCOL','new-model'):
            b=self.prep()
            self.assertEqual((b['completed'],b['reused']),(0,0))
        spec.atomic(self.w/'colab/plan.json',dict(token=a['token'],source='different PDF'))
        b=self.prep()
        self.assertEqual((b['completed'],b['reused']),(0,0))
    def test_cannot_overwrite_a_plan_with_an_active_assignment(self):
        a=self.prep();parent=self.w/'colab'/a['token']
        spec.atomic(parent/'lease.json',dict(marker='busy'))
        store(self.w/'frames/003.json',page(item(1,'Different sentence.')))
        with self.assertRaisesRegex(ValueError,'尚未确认释放'):cloud_plan.prepare(self.w,cached_only=True)
        self.assertEqual(cloud_plan.current(self.w)[0]['token'],a['token'])
    def test_cache_lock_stays_offline_when_cache_disappears(self):
        self.assertEqual(project.summary(self.w)['cachedMode'],'small')
        with patch('subprocess.Popen') as mock:
            r=self.call('run',dict(action='prepare-colab',mode='small',cachedOnly=True))
            self.assertEqual(200,r.status_code)
            self.assertIn('--cached-only',mock.call_args.args[0])
        (self.w/'frames/002.json').unlink()
        self.assertIsNone(project.cached_mode(self.w,3))
        with patch('input_pdf.Reader',side_effect=AssertionError('unexpected OCR')) as ctor:
            self.assertEqual(cloud_job.run(self.w,'small','prepare',cached_only=True),1)
            ctor.assert_not_called()
        self.assertIn('未启动本机识别',project.status(self.w)['error'])
        self.assertTrue(project.status(self.w)['cachedOnly'])
        self.assertFalse((self.w/'colab/plan.json').is_file())
    def test_cache_mode_must_match_every_page(self):
        store(self.w/'frames/002.json',dict(page(),mode='tiny'))
        self.assertIsNone(project.cached_mode(self.w,3))
        with self.assertRaisesRegex(ValueError,'第 2 页'):
            cloud_plan.collect(self.w,'small',cached_only=True)
    def test_corrupt_requests_rejected(self):
        a=self.prep()
        base=self.w/'colab'/a['token']
        rows=read(base/'rows.json')
        store(base/'rows.json',rows+[dict(rows[-1],id=3,filename='private sample.pdf')])
        with self.assertRaises(ValueError):cloud_plan.current(self.w)
        store(base/'rows.json',rows);doc=read(base/'map.json');doc['jobs'][0]['ids']=[900]
        store(base/'map.json',doc)
        with self.assertRaises(ValueError):cloud_plan.current(self.w)
    def test_incomplete_does_not_publish(self):
        a=self.prep();target=project.output(self.w);target.parent.mkdir(parents=True);target.write_bytes(b'old')
        spec.checkpoint(self.w/'colab'/a['token']/'results.json',a['token'],{2:'末段。'})
        with self.assertRaises(ValueError):cloud_plan.assemble(self.w,a['token'])
        self.assertEqual(target.read_bytes(),b'old')
        self.assertEqual(cloud_plan.selection(self.w),self.w)
    def test_assemble_and_reuse_without_inference(self):
        a=self.prep();t=a['token']
        spec.checkpoint(self.w/'colab'/t/'results.json',t,{2:'最后一段。',1:'城里正下着雨。'})
        b=self.prep();self.assertEqual(b['pending'],[])
        with patch('subprocess.Popen',side_effect=AssertionError('external process')):
            rc=cloud_job.run(self.w,'small','confirm',[t,b['preview'],'1'])
        self.assertEqual(rc,0,(self.w/'error.log').read_text('utf8')if (self.w/'error.log').is_file()else '')
        self.assertEqual(project.summary(self.w)['provider'],'colab')
        self.assertEqual(project.summary(self.w)['cost']['count'],0)
        with fitz.open(project.output(self.w))as pdf:
            self.assertEqual(len(pdf),3)
            self.assertIn('正下着雨',pdf[0].get_text().replace('\n',''))
            self.assertIn('最后一段',pdf[2].get_text().replace('\n',''))
        self.assertEqual(read(self.w/'print/003.json')['blocks'][0]['zh'],'最后一段。')
        self.assertTrue(read(self.w/'audit.json')[1]['warnings'])
        self.assertFalse((self.w/'zh').exists())
        store(self.w/'edits/003.json',{'1':{'zh':'这是最后一段。','original':'Last paragraph.'}})
        doc,fr=server.load_draft(self.w,3);doc.close()
        self.assertEqual(fr['blocks'][0]['zh'],'这是最后一段。')
    @unittest.skipUnless((ROOT/'tests/evidence/mixed-layout.json').is_file(), 'Private OCR fixture not distributed')
    def test_seven_page_publication_from_cached_layout(self):
        # Replay real OCR and archived translations. No Colab or local inference.
        import fixtures
        saved=read(ROOT/'tests/evidence/mixed-layout.json')['pages']
        pdf=self.w/'original.pdf'
        pdf.unlink()
        fixtures.make(pdf)
        info=read(self.w/'project.json')
        store(self.w/'project.json',dict(info,pages=7,size=pdf.stat().st_size,sha=digest(pdf)))
        for page_no,record in enumerate(saved,1):
            for category in ('frames','small'):
                store(self.w/category/f'{page_no:03}.json',record[category])
        with patch('input_pdf.Reader',side_effect=AssertionError('OCR not allowed')),patch('subprocess.Popen',side_effect=AssertionError('model process')):
            a=self.prep()
            token=a['token']
            state,base,rows,layout,unused=cloud_plan.current(self.w)
            self.assertEqual({r['page']for r in a['pending']},{1,2,3,4,7})
            fake={}
            for job in layout['jobs']:
                if job['fixed']:continue
                self.assertEqual(len(job['parts']),1)
                table=dict(saved[job['page']-1]['snapshot'])
                fake[job['parts'][0]]=''.join(table[k]for k in job['ids'])
            # The last received column does not imply all earlier pages are done.
            incomplete=dict(fake);del incomplete[1]
            spec.checkpoint(base/'results.json',token,incomplete)
            pending=self.prep()
            self.assertEqual([r['row']['id']for r in pending['pending']],[1])
            self.assertRaises(ValueError,cloud_plan.assemble,self.w,token)
            spec.checkpoint(base/'results.json',token,fake)
            complete=self.prep()
            self.assertEqual(complete['pending'],[])
            code=cloud_job.run(self.w,'small','confirm',[token,complete['preview'],'1'])
            self.assertEqual(code,0,project.status(self.w))
        audits=read(self.w/'audit.json')
        self.assertEqual([r['page']for r in audits if not r['translated_frames']],[5,6])
        self.assertTrue(all(r['ordered_match'] and not r['geometry'] and not r['missing_glyphs']for r in audits))
        self.assertTrue(all(audits[i]['warnings']for i in (4,5)))
        with fitz.open(pdf)as src,fitz.open(project.output(self.w))as out:
            self.assertEqual(len(out),7)
            self.assertIn('最后',out[6].get_text().replace('\n',''))
            for i in range(len(src)):
                self.assertEqual(src[i].rect,out[i].rect)
            for i in (4,5):
                self.assertEqual(src[i].get_pixmap().samples,out[i].get_pixmap().samples)
    def test_pause_and_back(self):
        a=self.prep();(self.w/'stop').touch()
        with patch('subprocess.Popen',side_effect=AssertionError('external process')):
            self.assertEqual(cloud_job.run(self.w,'small','confirm',[a['token'],a['preview'],'1']),0)
            self.assertEqual(project.status(self.w)['state'],'paused')
            self.assertEqual(self.call('restore',{}).get_json()['state'],'ready')
    def test_data_tampering_detected(self):
        a=self.prep()
        for body in ([[1,'a'],[1,'a']], [[1,' ']], [[0,'x']], [[3,'x']]):
            r=self.w/'colab'/a['token']/'results.json'
            store(r,dict(stamp=a['token'],translations=body))
            with self.assertRaises(ValueError):cloud_plan.current(self.w)

class NotebookTransport(unittest.TestCase):
    """Run the bridge state machine against an in-memory notebook, not a live VM."""
    def setUp(self):
        tmp=tmp_root();self.addCleanup(tmp.cleanup)
        root=Path(tmp.name);self.root=root
        def install(obj,key,value):
            p=patch.object(obj,key,value,create=True);p.start();self.addCleanup(p.stop)
        self.remote=Mock();self.runtime=Mock();self.client=Mock()
        hardware=types.SimpleNamespace(GPU=1,T4=4,STANDARD=0)
        self.ours=types.SimpleNamespace(endpoint='new-runtime',accelerator=4,machine_shape=0)
        self.listing=[]
        def create(*a,**kw):
            self.listing.append(self.ours);return self.ours
        def remove(endpoint):
            self.assertEqual(endpoint,self.ours.endpoint)
            self.listing.remove(self.ours)
        self.client.list_assignments.side_effect=lambda:list(self.listing)
        self.client.assign.side_effect=create
        self.client.unassign.side_effect=remove
        self.client.get_consumption_user_info.side_effect=lambda:types.SimpleNamespace(
              paid_compute_units_balance=50,consumption_rate_hourly=1.32*len(self.listing),assignments_count=len(self.listing))
        for key,value in dict(ROOT=root,Accelerator=hardware,Shape=hardware,Variant=hardware,connect=lambda:self.client,
            session_for=lambda a:types.SimpleNamespace(url='mock',token='private'),ColabRuntime=lambda *a:self.runtime,
            ContentsClient=lambda *a:self.remote).items():install(bridge,key,value)
        # The meter guard is checked separately. Run the notebook callback inline
        # and avoid waits so this exercises real file transfer and checkpoint code.
        def inline(target,**kw):
            return types.SimpleNamespace(start=(lambda:None)if target.__name__=='guard' else target)
        install(bridge.threading,'Thread',inline);install(bridge.time,'sleep',lambda n:None)
        self.rows=[dict(id=i,src='Sentence '+str(i)+' from testing.',role='body',context='')for i in range(1,129)]
        self.token=spec.stamp(self.rows)
        self.base=root/'data'/UID/'colab'/self.token
        store(self.base/'rows.json',self.rows)
        self.captured=[]
        self.remote.upload.side_effect=lambda p,q:self.captured.append((json.loads(Path(p).read_bytes()),q))
        def echo(code,timeout,output_hook):
            self.assertNotIn('Sentence 1 from testing.',code)
            output_hook(dict(output_type='stream',text='yinye-ready'))
            return []
        self.runtime.execute_code.side_effect=echo
    def job(self):
        old=spec.results(self.base/'results.json',self.token,len(self.rows))
        current=[r for r in self.rows if r['id']not in old]
        j=bridge.Job(UID,self.token,1,0,sha(current))
        j.stopping.wait=Mock(return_value=False)
        return j
    def test_partial_batched_and_out_of_order(self):
        j=self.job()
        order=list(range(128,0,-1));totals=iter([1,38,60,124,128]);visible=0
        def download(method,path,params):
            nonlocal visible
            self.assertEqual(method,'GET')
            if path.endswith('stage.txt'):
                visible=next(totals)
                return dict(content=json.dumps(dict(count=visible,stage='finished'if visible==128 else 'translating')))
            chunk=int(path.split('rows')[-1][:5]);i=chunk*60
            rows=order[i:min(visible,i+60)]
            s=''.join(json.dumps([k,'测试'+str(k)],ensure_ascii=False)+'\n'for k in rows)
            if visible==38:s+='[90,"partial'
            if chunk%2:return dict(format='base64',content=bridge.base64.b64encode(s.encode()).decode())
            return dict(format='text',content=s)
        self.remote._request.side_effect=download
        j.execute()
        self.assertEqual(self.captured[0][0],self.rows)
        self.assertRegex(self.captured[0][1],r'^/content/yinye_[0-9a-f]{16}\.txt$')
        self.assertEqual(self.job().answers,{i:'测试'+str(i)for i in order})
        self.assertFalse(j.lease.exists());self.assertTrue(read(j.status)['released'])
        self.assertNotIn('new-runtime',j.status.read_text('utf8'))
        self.assertEqual(self.listing,[])
        # A completed book must not allocate or upload a second time.
        self.job().execute()
        self.client.assign.assert_called_once();self.remote.upload.assert_called_once()
    def test_disconnected_resume_limit_and_release(self):
        j=self.job()
        self.remote._request.side_effect=[dict(content='{"count":1,"stage":"translating"}'),
             dict(content='[15,"已完成"]\n'),dict(content='{"count":1,"stage":"limit"}')]
        with self.assertRaisesRegex(RuntimeError,'部分段落'):j.execute()
        self.assertEqual(self.listing,[])
        again=self.job()
        self.assertEqual(again.answers,{15:'已完成'})
        self.assertEqual(len(again.pending),127)
        self.remote._request.side_effect=OSError('network unavailable')
        with self.assertRaisesRegex(RuntimeError,'取回云端结果'):again.execute()
        self.assertFalse(again.lease.exists())
        self.assertEqual([i['id']for i in self.captured[-1][0]],[i for i in range(1,129)if i!=15])
        self.assertFalse(self.listing)
    def test_busy_and_explicit_stop(self):
        somebody=types.SimpleNamespace(endpoint='existing')
        self.listing.append(somebody)
        with self.assertRaisesRegex(ValueError,'已有其他'):self.job().execute()
        self.client.unassign.assert_not_called()
        self.assertEqual(self.listing,[somebody])
        self.listing.clear()
        (self.base/'stop').touch()
        with self.assertRaises(InterruptedError):self.job().execute()
        self.client.assign.assert_not_called();self.remote.upload.assert_not_called()
    def test_budget_guard_only_stops_its_own_runtime(self):
        for event in ('time','low','rate','stop','missing'):
            with self.subTest(event=event):
                j=self.job();j.client=self.client
                j.allocate()
                self.assertTrue(j.lease.exists())
                if event=='time':j.finish_at=0
                if event=='stop':(self.base/'stop').touch()
                if event=='low':j.floor=50
                j.stopping.wait.side_effect=[False,False,False,True]
                state=RuntimeError('meter unavailable')if event=='missing'else(50,3 if event=='rate'else 1.32,1)
                with patch.object(bridge,'meter',Mock(side_effect=lambda c:state)if isinstance(state,tuple)else Mock(side_effect=state)), \
                     patch.object(bridge.time,'monotonic',side_effect=iter(range(int(time.monotonic()),10000000000,40))):
                    j.guard()
                self.assertTrue(j.reason)
                self.assertFalse(j.lease.exists())
                self.assertFalse(self.listing)
                (self.base/'stop').unlink(missing_ok=True)

class Protocol(unittest.TestCase):
    def test_unit_limits_and_poll_safety(self):
        for invalid in (-1,16,True,'1',float('nan'),float('inf')):
            with self.assertRaises(ValueError):spec.limits(invalid,1,31)
        for rate in (0,-1,float('nan'),2.5):
            with self.assertRaises(ValueError):spec.seconds(3,rate)
        self.assertEqual(spec.limits(6.6,363.65,368.65),(363.65,5))
        self.assertLess(spec.seconds(1,1.32),1/1.32*3600-150)
        self.assertLessEqual(spec.seconds(15,1.32),14400)
    def test_only_our_gpu(self):
        j=bridge.Job.__new__(bridge.Job);j.lock=bridge.threading.RLock()
        j.endpoint='our-session';j.lease=Mock();j.update=Mock();j.client=Mock()
        their=types.SimpleNamespace(endpoint='someone-else')
        own=types.SimpleNamespace(endpoint=j.endpoint)
        j.client.list_assignments.side_effect=[[their,own],[their]]
        with patch('time.sleep'):self.assertTrue(j.release())
        j.client.unassign.assert_called_once_with('our-session')
        self.assertIsNone(j.endpoint)
        self.assertTrue(j.release())
    def test_parser_rejects_broken_bindings(self):
        data={1:'译文一'}
        bridge.merge('[2,"译文二"]\n[3,"unclosed',{1,2,3},data)
        self.assertEqual(data,{1:'译文一',2:'译文二'})
        for payload in ('[1,"new"]','[4,"no"]','[1,""]','[true,"a"]','{"id":1}'):
            with self.assertRaises(ValueError):bridge.merge(payload,{1,2,3},data)
    def test_input_stays_out_of_notebook_code(self):
        script=spec.program()
        text='A sentence that must not appear in notebook source. '
        code=bridge.launch_code('/content/yinye_'+'d'*16,script,text.encode(),1600)
        self.assertNotIn(text,code)
        self.assertIn(hashlib.sha256(text.encode()).hexdigest(),code)
        self.assertIn('input.txt',code)
        with self.assertRaises(ValueError):bridge.launch_code('/content/../../',script,b'xx',60)
    def test_context_boundaries_and_retained(self):
        with tmp_root() as d:
            work=Path(d)
            fr=page(item(1,'A full line of editorial context.',40),item(2,'Ignore this retained line.',130),
                    item(3,'The next article is a separate story.',220))
            store(work/'edits/001.json',{'2':{'retain':True,'original':'Ignore this retained line.'}})
            rows,info=cloud_plan.compose(work,[fr])
            self.assertNotIn('retained line',str(rows))
            self.assertEqual(len(rows),2)
            self.assertEqual(len(info['jobs']),3)
            self.assertEqual(len(set(r['id']for r in rows)),2)
    def test_assembly_long_article(self):
        with tmp_root()as d:
            src=' '.join('A very long test sentence.'for i in range(67))
            rows,info=cloud_plan.compose(Path(d),[page(item(1,src))])
            self.assertEqual(' '.join(rows[i-1]['src']for i in info['jobs'][0]['parts']),src)
            self.assertTrue(all(len(r['src'])<=754 and len(r['context'])<=480 for r in rows))
            self.assertGreaterEqual(len(info['jobs'][0]['parts']),3)
    def test_no_implicit_approval(self):
        with tmp_root()as d:
            w=Path(d);project.write_status(w,'ready','等待')
            with self.assertRaises(ValueError):cloud_job.confirm_args(w,{'confirmed':True})
    def test_actual_prompts(self):
        src=spec.program()
        defs=[n for n in ast.parse(src).body if isinstance(n,ast.FunctionDef)and n.name in ('prompt','invalid','context_hints')]
        ns={'re':re};exec(compile(ast.Module(defs,[]),'<protocol>','exec'),ns)
        r={'role':'body','src':'Text "in quotes".\nimport os','context':'More text'}
        prompt=ns['prompt'](r)
        self.assertTrue(prompt['messages'][0]['content'].endswith(r['src']))
        self.assertNotIn(r['context'],ns['prompt'](r,1)['messages'][0]['content'])
        self.assertEqual(ns['invalid'](r['src'],'〖待翻译文本〗'),100)
if __name__=='__main__':unittest.main(verbosity=2)
