"""Repeatable offline checks. Tests never write to the original book or the user's editions."""
from __future__ import annotations
import json,sys,os,tempfile,unittest,copy,io,collections
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'engine'))
from scan import ROOT,CACHE,store,read,fitz,np,cv2,pixels,digest
from project import isolate
from layout import arrange,join_text,clean
from facts import risk,restore_contacts,contacts,discrepancies
from translate import use_glossary,literal,divide,context_for,normalize,connected
import names
from typeset import flow,choose
from refine import decide,issues
from plates import change_mask,erase
from export import check_accounting,build,render_page,signature
from suggest import infer_block
import pypdfium2 as pdfium
isolate()
issue=CACHE/'eb3b2c202f9fc5cc'
class Language(unittest.TestCase):
    def test_percent_needs_the_unit_as_well_as_the_digits(self):
        from edition_checks import percentage_cues as check
        for en,zh in [
            ('Its price rose 4.8 this week.','本周价格涨了４.８％。'),
            ('Up 2.40 points.','涨幅为百分之2.4。'),
            ('The team reported 1,000.','该组报称为1,000%。'),
        ]:
            self.assertIn('未找到',check(en,zh)[0])
        self.assertIn('漏译',check('Rents rose 12 PCT last year.','去年租金上涨12。')[0])
        self.assertIn('漏译',check('A 2.05-percent increase.','增长2.05。')[0])
        for en,zh in [
            ('Gains of 3 to 7 percent.','涨幅在3%到7%之间。'),
            ('Growth of 10 per cent.','增长10％。'),
            ('The share fell 70%.','占比降了七成。'),
            ('The share fell 20%.','20岁的人中占五分之一。'),
            ('100 percent of respondents agreed.','100位受访者全部同意。'),
            ('10 out of 100 agreed.','10%的人同意。'),
            ('A 5/100 split.','占5%。'),
            ('After tripling in 2000.','2000年增长了200%。'),
            ('They leased 5 buildings.','其中有15%。'),
            ('It now costs 2.15.','增长15%。'),
            ('A half-point rise.','增长0.5个百分点。'),
            ('From 2 to 2.5 pct.','从2%到2.5%。'),
            ('The change was 50 basis points.','涨了50个基点。'),
            ('It rose 30 percent in 30 days.','30天内上涨了三成。'),
            ('It rose 127.4%.','上升7.4。'),
            ('They mentioned 40, not 40.','他们说的是40%。'),
            ('40 percent in 10 days.','10天上涨40个百分点。'),
            ('30 were expected.','预计30人。'),
            ('No figures.','增长15%。')]:
            self.assertEqual(check(en,zh),[],(en,zh))

    def test_publication_abbreviations_are_advisory_and_page_local(self):
        from edition_checks import paper_cues
        def probe(en='The Times reported it.',zh='《泰晤士报》报道了此事。',**kwargs):
            head=dict(id=21,role='running',src='THE NEW YORK TIMESWORLD, 2025',zh='纽约时报 国际')
            para=dict(id=5,role='body',src=en,zh=zh,flags=['识别待核'],**kwargs)
            return [head,para]
        for en,zh in [('THE TIMES reported it.','《泰晤士报》报道了此事。'),
                      ('He spoke to The Times.','他告诉《泰晤士报》。')]:
            blocks=probe(en,zh)
            paper_cues(blocks);paper_cues(blocks)
            self.assertEqual(blocks[1]['flags'],['识别待核','报刊简称与页眉可能不符'])
            self.assertEqual(blocks[1]['variants'],[dict(src='The Times',form='纽约时报',block=21,kind='publication')])
            self.assertEqual(blocks[1]['zh'],zh)
        for row in [probe('Reports in The Times of London.'),probe('A British story in The Times.'),
                    probe('London news in The Times.'),probe('The Sunday Times wrote it.'),
                    probe('A letter to The Times of India.'),probe('The Times Square parade.'),
                    probe('The Times of 1984.'),probe('An article in the newspaper.'),
                    probe()[1:],probe(retain=True),probe(manual=True),probe(reviewed=True),probe(chain=[5,8])]:
            old=copy.deepcopy(row)
            paper_cues(row);self.assertEqual(row,old)
        for key,value in [('role','title'),('src','THE TIMES'),('zh','泰晤士报'),('retain',True)]:
            row=probe();row[0][key]=value
            paper_cues(row);self.assertNotIn('variants',row[1])
        for src,zh,alt in [('The Washington Post','华盛顿邮报','纽约邮报'),('New York Post','纽约邮报','华盛顿邮报')]:
            headers=probe('He said in The Post.',alt+'报道。')
            headers[0].update(src=src,zh=zh)
            paper_cues(headers);self.assertEqual(headers[1]['variants'][0]['form'],zh)

    def test_spelling_confirmation_needs_several_distinct_mentions(self):
        from paper_names import flag_variants,references
        rows=[('Director Alex Fenwick came.', '导演亚历克斯·芬维克到了。'),
            ('Fenwick left at noon.', '芬维克中午离开。'),
            ('The talk by Fenwick was on art.', '芬维克谈的是艺术。'),
            ('Fenwick came again.', '芬威克又来了。')]
        def blocks(pairs):
            return [dict(id=i,role='body',src=s,zh=t,flags=[])for i,(s,t) in enumerate(pairs,1)]
        source=blocks(rows)
        self.assertEqual(references(source),[(4,'Fenwick','芬维克',1,'name')])
        for invalid in (source[:2],source[:2]+source[-1:],
                blocks([rows[0],rows[0],rows[0],rows[-1]]),
                blocks(rows[:-1]+[('Fenwick later spoke.', '她随后发言。')]),
                blocks(rows+[('Somebody met Gary Fenwick.', '有人见到加里·芬维克。')])):
            self.assertEqual(references(invalid),[])
        for mark in ('linked_page','chain','retain','manual','addition','auto_cell'):
            changed=copy.deepcopy(source);changed[-1][mark]=True
            self.assertEqual(references(changed),[])
        approved=copy.deepcopy(source);approved[-1]['reviewed']=True
        flag_variants(approved)
        self.assertEqual(approved[-1]['flags'],[])
        flag_variants(source);flag_variants(source)
        self.assertEqual([(b['src'],b['zh'])for b in source],rows)
        self.assertEqual(source[-1]['flags'],['同页人名待核'])
        self.assertEqual(len(source[-1]['variants']),1)
        self.assertEqual(source[-1]['variants'][0]['block'],1)

    def test_titles_across_quotes_and_captions(self):
        from paper_names import references
        pairs=[('We saw “Blue Road.”','我们看了《蓝路》。'),
               ('"Blue Road" has just opened.','《蓝路》才上映。'),
               ('Actors in "Blue Road," on the left.','左图为《蓝色道路》的演员。')]
        data=[dict(id=k,role='caption',src=s,zh=z)for k,(s,z)in enumerate(pairs,1)]
        self.assertEqual(references(data),[(3,'Blue Road','蓝路',1,'work')])
        self.assertEqual(references(data[:2]),[])
        data[2]['zh']='该片的演员还参演了《明天》。'
        self.assertEqual(references(data),[])
        data[2].update(src='Performers in "Blue Road" and "Always".',zh='《明天》和《蓝路》的演员。')
        self.assertEqual(references(data),[])

    def test_distinguish_positions_and_claims_from_glosses(self):
        from editor_checks import editorial_cues as cues
        cases=[
           ("I'm viewed as an outsider.","在我看来，我是局外人。","别人都把我当外人。","body"),
           ("He was the oldest man to win the prize.","他最早获奖，年纪最大。","他是获奖时年纪最大的人。","body"),
           ("Three buildings burned.","三栋建筑物被烧毁。","三栋建筑物起火。","body"),
           ("Below, left, Jon Grant, right, talks to Han.","左下图为格兰特；右图：他与韩交谈。","左下图中格兰特（右）与韩交谈。","caption"),
           ("The loose ball was theirs.","他们拿到了松散的球。","他们抢到了这个无主球。","body"),
           ("Can we talk rq?","我们可以 real quick 聊吗？","能聊两句吗？","dialogue"),
           ("Main St MA 01101413.555.0101","主街 01101413.555.0101","主街 邮编01101，电话413.555.0101","small")]
        for src,bad,good,role in cases:
            self.assertTrue(cues(src,bad,role),src)
            self.assertEqual(cues(src,good,role),[],src)
        self.assertFalse(cues("Two homes burned down.","两栋房屋烧毁。","body"))
        self.assertFalse(cues("The first and youngest member to join.","他是第一位加入的，也是最年轻的。","body"))
        self.assertFalse(cues("He took a loose ball.","对手组织松散的球队没有抢到球。","body"))
        self.assertFalse(cues("Best time to talk rq","我们可以 real quick 聊吗？","title"))
    def test_numbers_and_slashes_survive_export(self):
        from export import collect_text,subset_save,read_overlay
        from typeset import paint
        text='上接A9版　摄影／陈　12.75%　$300　ID-32'
        b={'id':1,'role':'body','zh':text,'runs':[(text,15,60,14,'Song',0,400)]}
        fr={'size':[500,120],'blocks':[b]};used={}
        self.assertEqual(collect_text(fr,used),text)
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'edition.pdf'
            with fitz.open() as d:
                p=d.new_page(width=500,height=120)
                self.assertFalse(paint(p,fr))
                subset_save(d,out,used)
            with fitz.open(out) as d:self.assertEqual(read_overlay(d[0]),text)
        b['zh']=text.replace('12.75','12.57')
        with self.assertRaises(ValueError):collect_text(fr,used)
    def test_separate_photo_locators_and_corners(self):
        s='The skaters in Norway, above and left. Center, the coach.'
        self.assertIn('多图位置待核',issues(s,'左上图为在挪威的滑冰运动员，中图为教练。','caption'))
        self.assertIn('图注方位待核',issues(s,'上图和左图为在挪威的运动员。','caption'))
        self.assertEqual(issues(s,'上图和左图为在挪威的运动员，中图为教练。','caption'),[])
        self.assertFalse(issues('An Austrian skier, upper left.','左上图为奥地利滑雪运动员。','caption'))
        self.assertFalse(issues('He was in the right place when she left town.','她离开城市时，他恰好在那里。','caption'))
        self.assertFalse(issues('From left: Jane and John.','左起为简、约翰。','caption'))
        self.assertFalse(issues('A new medical center, in Rome.','罗马新建的医疗中心。','caption'))
    def test_image_credits_not_a_route(self):
        self.assertEqual(literal('VIA DARREN LINSE','caption'),'图片由DARREN LINSE提供')
        self.assertEqual(literal('PHOTOGRAPHS BY R. SMITH FOR THE NEW YORK TIMES','credit'),'摄影　R. SMITH／纽约时报')
        self.assertEqual(literal('S. ANDERS/THE CANADIAN PRESS, VIA ASSOCIATED PRESS','credit'),'摄影　S. ANDERS／加拿大通讯社，经美联社提供')
        self.assertEqual(literal('P. DOE. VIA REUTERS','credit'),'摄影　P. DOE，经路透社提供')
        self.assertIsNone(literal('VIA NEW YORK','body'))
        self.assertIsNone(literal('VIA an airport near home.','caption'))
        self.assertEqual(literal('3 TELEVISION','rubric'),'3　电视')
    @unittest.skipUnless((issue/'project.json').is_file(), 'Private newspaper fixture not distributed')
    def test_printed_folios_and_repeated_jumps(self):
        import continuation as cont
        pairs,left=cont.find(issue,52)
        self.assertEqual(left,[])
        actual={(a['page'],a['id'],b['page'],b['id'])for a,b in pairs}
        self.assertEqual(actual,{(1,38,10,6),(1,52,13,6),(1,68,16,10),(1,70,17,5),(1,48,18,8),
          (1,53,19,8),(25,38,27,5),(25,19,28,44),(25,40,29,8),(25,39,29,40),
          (37,34,40,22),(37,15,41,4),(37,33,42,4),(45,28,51,4)})
        a,b=next((a,b) for a,b in pairs if b['page']==27)
        self.assertIn('one-third a decade ago.',join_text([a['src'],b['src']]))
        self.assertEqual(literal(b['prefix'],'nav'),'上接商业版头版')
        markers=[m for pair in pairs if pair[1]['page']==29 for m in pair]
        right,wrong=cont.resolve(markers[::-1],{25:'B1',29:'B5'})
        self.assertEqual({(a['id'],b['id'])for a,b in right},{(39,40),(40,8)})
        self.assertFalse(wrong)
        self.assertFalse(cont.resolve(markers,{25:'C1',29:'B5'})[0])
        self.assertFalse(cont.resolve(markers,{25:'B1'})[0])
        # Equally plausible jumps in two articles should never be joined by chance.
        ambiguous=[dict(m,src='began construction' if not m['to'] else 'In the afternoon they')for m in markers]
        self.assertEqual(len(cont.resolve(ambiguous,{25:'B1',29:'B5'})[1]),2)
    def test_phrase_boundaries_do_not_drop_turnover_text(self):
        import continuation
        loc=issue/'colab/plan.json'
        if not loc.exists():self.skipTest('Cloud sample not present')
        path=loc.parent/read(loc)['token']/'book'/issue.name/'continuations.json'
        if not path.exists():self.skipTest('Cloud run not ready')
        count=0
        for rec in read(path)['pairs']:
            a,b=rec['start'],rec['end']
            x=a['zh'];y=b['zh'].split('\n')[-1];t=x+y
            older=continuation.divide_pair(a,b,t,phrases=False)
            left,right=continuation.divide_pair(a,b,t)
            self.assertEqual(left+right,t)
            self.assertNotIn(right[0],'，。！？：；、）》】”’')
            if older[0][-1] in '，。！？：；、”’':self.assertEqual(older,(left,right))
            if older[0]!=left:count+=1
        self.assertEqual(count,3)
        # Preserve the original fallback when a string cannot be split.
        self.assertIsNone(continuation.divide_pair({'src':'he'},{'src':'re'},'我'))
        self.assertIsNone(continuation.divide_pair({'src':'abc'},{'src':'def'},'ABCDEF'))
    @unittest.skipUnless((issue/'project.json').is_file(), 'Private newspaper fixture not distributed')
    def test_reading_links_use_printed_folios_and_export_order(self):
        from reading_links import ReadingLinks,verify
        def simulate(numbers,retain=None):
            stats=[dict(page=n) for n in numbers]
            nav=ReadingLinks()
            with fitz.open() as out:
                for no in numbers:
                    f=read(issue/'print'/f'{no:03}.json')
                    for b in f['blocks']:
                        if (no,b['id'])==retain:b['retain']=True
                    out.new_page(width=460+no,height=720+no*2)
                    nav.collect(issue,no,f)
                nav.add(out,stats)
                with fitz.open(stream=out.tobytes(garbage=3,deflate=True),filetype='pdf') as complete:
                    for page,row in zip(complete,stats):verify(page,row)
            return [r['reading_links']for r in stats]
        self.assertEqual(simulate([27]),[[]])
        self.assertEqual(simulate([25,27],(25,43)),[[],[]])
        back,forward=simulate([27,25])
        self.assertEqual([q['index']for q in back+forward],[1,0])
        self.assertEqual([q['target']for q in back+forward],[25,27])
        # The return label is embedded in a block with body material.
        b=next(q for q in read(issue/'print/027.json')['blocks']if q['id']==5)
        self.assertLess(back[0]['area'][3],b['runs'][1][2])
        self.assertEqual(simulate([27,25,25]),[[],[],[]])
    @unittest.skipUnless((issue/'project.json').is_file(), 'Private newspaper fixture not distributed')
    def test_translated_jump_is_atomic_and_keeps_label(self):
        import continuation as cont
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            for page,source in [(1,25),(2,27)]:
                frame=read(issue/'zh'/f'{source:03}.json')
                if page==1:
                    frame['blocks']=[b for b in frame['blocks']if b['id']in(38,43)]
                store(p/'zh'/f'{page:03}.json',frame)
                store(p/'small'/f'{page:03}.json',read(issue/'small'/f'{source:03}.json'))
            translation='赢家拿走大头反映了经济中一个更普遍的趋势，各行业里规模最大、利润最高的企业都在甩开同行。如今标普500指数中排名前20的公司约占总市值的一半，而十年前只占三分之一。'
            result=cont.rebuild(p,2,lambda s:translation)
            self.assertEqual(len(result['pairs']),1)
            a=read(p/'zh'/'001.json');b=read(p/'zh'/'002.json')
            cont.apply(a,p,1);cont.apply(b,p,2)
            self.assertEqual(a['blocks'][0]['linked_page'],2)
            self.assertEqual(b['blocks'][4]['linked_page'],1)
            self.assertTrue(b['blocks'][4]['zh'].startswith('上接商业版头版\n'))
            self.assertEqual(a['blocks'][0]['zh']+b['blocks'][4]['zh'].split('\n',1)[1],translation)
            other=read(p/'zh'/'002.json');changed=copy.deepcopy(other)
            changed['blocks'][4]['src']='pasted from another story'
            store(p/'zh'/'002.json',changed)
            stale=read(p/'zh'/'001.json');cont.apply(stale,p,1)
            self.assertNotIn('linked_page',stale['blocks'][0])
            self.assertIn('跨页接续待核',stale['blocks'][0]['flags'])
            store(p/'zh'/'002.json',other)
            result=cont.rebuild(p,2,lambda s:'')
            self.assertFalse(result['pairs'])
            raw=read(p/'zh'/'001.json')
            cont.apply(raw,p,1)
            self.assertIn('跨页接续待核',raw['blocks'][0]['flags'])
    @unittest.skipUnless((issue/'project.json').is_file(), 'Private newspaper fixture not distributed')
    def test_cross_quote_join(self):
        fr=read(issue/'frames'/'022.json')
        def groups():
            return {tuple(b['id']for b in g) for g in connected(fr['blocks'],photos=fr['photos'])}
        self.assertIn((59,42),groups())
        fr['blocks'][43]['role']='body'
        self.assertNotIn((59,42),groups())
        fr=read(issue/'frames'/'033.json')
        self.assertIn((17,20),groups())
        self.assertNotIn((17,6),groups())
        self.assertIn((35,6),groups())
        self.assertIn((34,29),groups())
        self.assertEqual(join_text(['after Mc-','Kenna left.']),'after McKenna left.')
        self.assertEqual(join_text(['the French-','Canadian actor']),'the French-Canadian actor')
    def test_short_display_names_and_long_paragraphs(self):
        b=dict(zh='Anthropic上市，拉近与英伟达的距离',role='title',em=59,lines=[[0,0,270,61]]*4,flags=[])
        runs=choose(b,21,[0,0,275,260])
        self.assertTrue(any('Anthropic' in row[0] for row in runs))
        para='这是一句足够长的读者来信正文，原来那一行放不下时应自动回行。'
        b.update(zh=para+'\n签名',role='body',em=20)
        rows=choose(b,20,[0,0,232,104])
        self.assertEqual(''.join(r[0]for r in rows[:-1]),para)
        self.assertEqual(rows[-1][0],'签名')
        self.assertFalse(b['flags'])
    @unittest.skipUnless((issue/'project.json').is_file(), 'Private newspaper fixture not distributed')
    def test_market_labels_require_context(self):
        from translate import markets_page
        self.assertTrue(markets_page(read(issue/'frames'/'026.json')['blocks']))
        self.assertFalse(markets_page([{'src':'Volume'},{'src':'Best performers'},{'src':'Turn up the volume'}]))
        self.assertEqual(literal('VOLUME','market'),'成交量')
        self.assertIsNone(literal('Volume','body'))
        self.assertEqual(literal('Best performers','market'),'涨幅榜')
        self.assertEqual(literal('3 month performance: -3.7%','market'),'近3个月涨跌幅　-3.7%')
        self.assertEqual(literal('DowJonesIndustrials52,486.49↑+0.5%','market'),'道琼斯工业平均指数　52,486.49　↑+0.5%')
        self.assertEqual(literal('3 ENERGY','running'),'3　能源')
        self.assertEqual(literal('FACTSET','title'),'FactSet')
    def test_dialogue_roles(self):
        from editorial import conversation_ids,dialogue_context
        def block(i,t,role='body'):
            return dict(id=i,src=t,role=role,b=[20,60*i,430,60*i+30],em=19)
        page=[block(1,'iOS Messages Fri, Nov 8 at 3:10 P.M.'),block(2,'Give me a minute.'),block(3,'Copy','sub'),
              block(4,'iOS Messages Sat, Nov 9 at 12:09 A.M.'),block(5,'You coming tonight?'),block(6,'Oct. 31, 2024','sub')]
        self.assertEqual(conversation_ids(page),{2,3,5})
        self.assertFalse(conversation_ids(page[1:3]))
        self.assertIn('minute',dialogue_context(page,page[2],{2,3,5}))
        self.assertNotIn('Copy',dialogue_context(page,page[4],{2,3,5}))
        self.assertIsNone(literal('Copy','sub'))
        self.assertEqual(literal('Copy','dialogue'),'收到')
        self.assertEqual(literal(page[3]['src']),'iOS 信息\n11月9日 周六 00:09')
        self.assertEqual(literal('Tue, May 4 at 12:05 P.M.'),'5月4日 周二 12:05')
        self.assertIn('时间待核',issues('Leaving tn?','你走吗？','dialogue'))
        self.assertIn('聊天缩写待核',issues('Text me rn please.','请给RN发短信。','dialogue'))
    def test_meaning_changes(self):
        self.assertIn('语义可能相反',risk('She quit smoking.','她怎么也戒不了烟。'))
        self.assertNotIn('语义可能相反',risk('She quit smoking.','她已经戒烟了。'))
        self.assertIn('身份待核',risk('He was born into slavery.','他生于奴隶制时代。'))
        self.assertNotIn('身份待核',risk('He was born into slavery.','他生来就是奴隶。'))
        self.assertIn('损失对象待核',risk('They grieved over the loss of their shop.','他们承受着丧亲之痛。'))
        self.assertIn('同姓人物待核',risk('Mr. Jones wrote to Ms. Jones.','琼斯给琼斯写信。'))
    def test_newspaper_claims_not_extra_certainty(self):
        from colab_link.language import context_hints,caution
        self.assertIn('年龄范围待核',risk('The witness was in her late teens.','目击者刚满十八岁。'))
        self.assertNotIn('年龄范围待核',risk('The witness was in her late teens.','目击者年近20岁。'))
        self.assertNotIn('年龄范围待核',risk('He was 17 when they left.','他们离开时他17岁。'))
        self.assertIn('转述立场待核',risk("She maintained it was not true.",'她的说法一直不对。'))
        self.assertNotIn('转述立场待核',risk("She maintained it was not true.",'她始终坚称这不属实。'))
        self.assertNotIn('转述立场待核',risk("The editor found her story to be false.",'编辑发现她的说法不实。'))
        self.assertIn('保险含义待核',risk("The car crash might affect his insurance.",'出了车祸，为保险起见。'))
        self.assertNotIn('保险含义待核',risk("The car crash might affect his insurance.",'车祸可能影响他的保费。'))
        self.assertFalse(context_hints('Retain the RQ identifier.','body'))
        self.assertTrue(context_hints('Can you stop by rq?','dialogue'))
        self.assertIn('应答语待核',caution('Copy that.','复制那段。','dialogue'))
        self.assertNotIn('应答语待核',caution('Copy that.','复制那段。','body'))
    def test_slightly_larger_reply_inside_messages(self):
        from editorial import conversation_ids
        def key(i,s,em):return dict(id=i,role='sub',src=s,b=[0,i*40,203,i*40+20],em=em)
        items=[key(1,'WhatsApp',18),key(2,'iOS Messages',18),key(3,'Copy',27),
               key(4,'Copy',42),key(5,'COPYRIGHT AND FAIR USE',27)]
        self.assertEqual(conversation_ids(items,20),{3})
        self.assertFalse(conversation_ids(items[2:],20))
        self.assertNotIn('同姓人物待核',risk('Mr. Jones wrote to Ms. Jones.','琼斯先生给琼斯女士写信。'))
        self.assertIn('拘留对象待核',risk('Parents can ask a friend to look after their kids if they get detained.','子女被拘留时，父母可以请朋友照料。'))
        self.assertIn('球员身份待核',risk('She scored two goals during her tenure.','她执教期间踢进两个球。'))
        self.assertIn('额外说明',issues('A river runs through town.','待译原稿：一条河穿城而过。','body'))
    def test_reject_instructions_in_translation(self):
        from translate import translate_text
        class Replies:
            texts=iter(['待译原稿：今天停课。','今天停课。'])
            def generate(self,*args,**kwargs):return next(self.texts)
        self.assertEqual(translate_text(Replies(),'School is closed today.','body'),'今天停课。')
    def test_inset_and_adjacent_story(self):
        def b(i,text,rect,role='body'):
            return dict(id=i,src=text,b=rect,lines=[rect],em=20,indent=False,role=role)
        a=b(1,'They remember their families and that',[40,570,340,700])
        right=b(2,'war that changed everything.',[355,320,652,395])
        cont=b(3,'will only grow more difficult.',[42,1320,340,1385])
        photo=[42,730,340,1170]
        cap=b(4,'A family at home.',[45,1190,320,1280],'caption')
        def chains(items):
            return [[q['id']for q in g] for g in connected(items,photos=[photo]) if len(g)>1]
        self.assertEqual(chains([a,right,cont,cap]),[[1,3]])
        self.assertEqual(chains([a,right,cont,cap,b(5,'New feature',[5,720,37,780],'title')]),[[1,2]])
        self.assertEqual(chains([b(1,'His family wanted to move to Puerto',a['b']),b(2,'Rico. The island was home.',right['b'])]),[[1,2]])
    @unittest.skipUnless((issue/'project.json').is_file(), 'Private newspaper fixture not distributed')
    def test_wide_gutter_and_sentence_aside(self):
        for n,a,b in [(23,14,15),(42,35,21),(49,2,3)]:
            fr=read(issue/'frames'/f'{n:03}.json')
            def joined():
                return [[v['id']for v in g]for g in connected(fr['blocks'],photos=fr['photos'])if len(g)>1]
            self.assertIn([a,b],joined())
            fr['blocks'][b-1]['indent']=True
            self.assertNotIn([a,b],joined())
            fr['blocks'][b-1]['indent']=False
            if n==49:
                fr['photos']=[]
                self.assertNotIn([a,b],joined())
            if n==42:
                fr['blocks'].append({'role':'title','id':998,'src':'Different story','b':[460,1940,666,2050],'em':64})
                self.assertNotIn([a,b],joined())
    def test_no_join_across_sections_or_puzzle_clues(self):
        def block(i,s,x,y,role='body'):
            r=[x,y,x+250,y+60]
            return dict(id=i,src=s,b=r,lines=[r],em=18,indent=False,role=role)
        def chains(*items):
            return [[b['id'] for b in g] for g in connected(list(items)) if len(g)>1]
        start=block(1,'The rally began on',10,800)
        next_week=block(2,'Sunday after the vote.',280,210)
        self.assertEqual(chains(start,next_week),[[1,2]])
        self.assertEqual(chains(start,block(2,'On Friday, the minister met them.',280,210)),[])
        heading=block(3,'ELECTIONS',280,146,'rubric')
        self.assertEqual(chains(start,next_week,heading),[])
        a=block(4,'23 Greek letter 24 Gym item',10,800)
        other=block(5,'32 Red sea port',280,210)
        self.assertEqual(chains(a,other,block(6,'PUZZLE BY SOMEONE',10,25,'caption')),[])
        self.assertEqual(chains(block(1,'They ran for — or around',10,200),block(2,'— the newly opened gate.',10,263)),[[1,2]])
    def test_column_across_multiple_photos(self):
        a=dict(id=1,role='body',indent=False,em=20,src='She decided to buy insur-',b=[20,700,300,750],lines=[[20,700,300,750]])
        b=dict(id=2,role='body',indent=False,em=20,src='ance for the car.',b=[1130,230,1410,253],lines=[[1130,230,1410,253]])
        photo=[317,232,1110,512]
        def chains(parts,pics):
            return [[v['id'] for v in g] for g in connected(parts,photos=pics) if len(g)>1]
        self.assertEqual(chains([a,b],[photo]),[[1,2]])
        self.assertEqual(chains([a,b],[]),[])
        self.assertEqual(chains([a,b,dict(a,id=3,b=[335,540,590,560],role='by',src='By M. Doe')],[photo]),[])
    def test_honorific_collision(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'tmp') as d:
            tmp=Path(d)
            pairs=[('Mr. Wu grew up in Rome.','吴先生在罗马长大。'),('Ms. Wu was born in Paris.','吴女士出生于巴黎。'),
                   ('Ms. Hyde has arrived.','海德已经到了。'),('Ms. Hyde moved to Rome.','海德搬到罗马了。')]
            store(tmp/'zh/001.json',dict(blocks=[dict(src=s,zh=t,role='body')for s,t in pairs]))
            self.assertEqual([e['name']for e in names.plan(tmp,[1])],['Hyde'])
    @unittest.skipUnless((ROOT/'proof'/(issue.name+'.terms.json')).is_file(), 'Private newspaper fixture not distributed')
    def test_names_scoped(self):
        use_glossary(issue)
        self.assertEqual(literal('Mr. Huang'),'黄仁勋')
        use_glossary(Path('unknown'))
        self.assertIsNone(literal('Mr. Huang'))
        self.assertEqual(literal('Jensen Huang'),'黄仁勋')
    def test_contacts(self):
        self.assertEqual(restore_contacts('Write to letters@our-daily.news.','请致信letter@our-daily.news。'),'请致信letters@our-daily.news。')
        self.assertEqual(contacts('https://example.com/a?b=2，来电 212-808-6789。'),['https://example.com/a?b=2','212-808-6789'])
        self.assertIn('联系方式待核',risk('Send us a note at editor@nyt.com.','请写信给我们。'))
    def test_anchors(self):
        self.assertEqual(literal('Continued on Page D6'),'下转D6版')
        self.assertEqual(literal('From Page A1'),'上接A1版')
        self.assertEqual(join_text(['A differ-','ent town.']),'A different town.')
        self.assertEqual(join_text(['A well-','known actor']),'A well-known actor')
        self.assertEqual(clean('June 11,PAGE A1'),'June 11, PAGE A1')
        self.assertEqual(literal('THE DAILY / TUESDAY / 2026','running'),'THE DAILY / 星期二 / 2026年')
    def test_numbers(self):
        self.assertFalse(any(discrepancies('The 12-page book costs $4.','这本书共12页，售价4美元。')))
        self.assertFalse(any(discrepancies('At least $2.5 billion was spent by 2026.','到2026年，至少花掉25亿美元。')))
        self.assertIn('数字待核',risk('The project cost $2.5 billion.','项目耗资2.5亿美元。'))
        self.assertIn('数字待核',risk('The plan adds almost 16,000 jobs.','这一计划可新增近16万个岗位。'))
        self.assertIn('数量级待核',risk('Tens of thousands of people spoke up.','数十万人发声。'))
        self.assertFalse(any(discrepancies('The Fed raised rates by 25 basis points.','美联储加息0.25个百分点。')))
        self.assertFalse(any(discrepancies('The Fed chose a quarter-point increase.','美联储加息25个基点。')))
        self.assertIn('利率单位待核',risk('The Fed raised rates by 0.5 percentage points.','美联储加息0.5%。'))
        self.assertIn('下限待核',risk('The city added at least 37 beds.','该市增加了37张床位。'))
    def test_equivalent_news_quantities(self):
        from quantities import missing_years,unit_risks
        for src,zh in [
            ('He retired after the 2019-20 season.','他在2019至2020赛季后退役。'),
            ('During the 2024- 25 season','2024—25赛季'),
            ('The 1970s and 1980s','上世纪七八十年代'),
            ('More than 400,000 service members.','40多万名军人。'),
            ('He ate 4,500 calories a day.','每天摄入4500千卡。'),
            ('The share was 60 percent.','占六成。'),
            ('He hit .254 last summer.','他去年夏季的打击率为2成54。'),
            ('About five million homes.','约500万户家庭。'),
            ('They called at 8:08 P.M.','他们在20:08打来电话。'),
            ('By 4 p.m. on Friday.','周五下午4时以前。'),
            ('They met at 6:30 p.m. and 6:50 p.m.','傍晚6时30分和6时50分见面。'),
            ('He raised rates by half a percentage point.','他把利率上调0.5个百分点。')]:
            self.assertFalse(any(discrepancies(src,zh)),(src,zh,discrepancies(src,zh)))
            self.assertFalse(missing_years(src,zh))
            self.assertFalse(unit_risks(src,zh))
        self.assertIn('2025',missing_years('In 2024-25','2024年'))
        self.assertIn('1970',missing_years('The 1970s','上世纪80年代'))
        self.assertIn('时刻待核',unit_risks('We met at 3:09 p.m.','我们在下午3时19分见面。'))
        self.assertIn('时刻待核',unit_risks('We met at 12:09 a.m.','我们在12:09见面。'))
        self.assertIn('币种待核',unit_risks('Revenue rose by €10 million.','营收增加1000万美元。'))
        self.assertFalse(unit_risks('Revenue rose by €10 million.','营收上升1000万欧元。'))
        self.assertIn('百分比单位待核',unit_risks('It grew by 10 percent in May.','5月份增长了10个百分点。'))
        self.assertFalse(unit_risks('It rose by 10 percentage points.','提高10个百分点。'))
        self.assertTrue(any(discrepancies('Last year he hit .211.','去年他的打击率为2成12。')))
        self.assertTrue(any(discrepancies('Over 400,000 people.','4万多人。')))
    def test_titles_in_context(self):
        self.assertIn('军衔待核',risk('Maj. Amy Kelly was a pilot.','艾米·凯利中士是一名飞行员。'))
        self.assertNotIn('军衔待核',risk('Maj. Gen. Leon Cole spoke to the pilots.','利昂·科尔少将向飞行员讲话。'))
        self.assertNotIn('军衔待核',risk('Major League Baseball is popular on base.','美国职棒大联盟在基地很受欢迎。'))
        self.assertIn('法规名称待核',risk('The agency called it a Title VII violation.','该机构称此举违反了《平等就业机会法》第七条。'))
    def test_multipliers(self):
        from quantities import multiplier_mismatch
        for s,t,wrong in [
            ('Costs can double, even triple.','费用可能翻上一番或两番。',True),
            ('Costs can double, even triple.','费用可能翻倍，甚至增至三倍。',False),
            ('Sales tripled.','销量增长了两倍。',False),('Sales tripled.','销量翻了两番。',True),
            ('Sales doubled.','销量增长至两倍。',False),('Sales doubled.','销量增长两倍。',True),
            ('A fourfold increase.','升至原来的4倍。',False),
            ('He doubled down on his claim.','他加倍坚持自己的看法。',False),
            ('A triple play.','这场三杀让观众倍感振奋。',False),
            ('It was twice as high.','高度是原来的三倍。',True)]:
            self.assertEqual(wrong,multiplier_mismatch(s,t),(s,t))
    def test_semantics(self):
        self.assertIn('否定待核',risk('The council did not accept the plan.','议会通过了计划。'))
        self.assertNotIn('否定待核',risk('The council did not accept the plan.','议会未通过计划。'))
        self.assertIn('时间跨度待核',risk('The first round of talks in nine months was held on Tuesday.','首轮会谈历时九个月，于周二举行。'))
        self.assertNotIn('时间跨度待核',risk('The first round of talks in nine months was held on Tuesday.','时隔九个月，双方周二首次举行会谈。'))
        self.assertIn('残留外文',issues('The city was busy.','城市里一片frantic的景象。','body'))
        self.assertIn('标题可能增译',issues('A City Reads in Two Languages','双语阅读城市活动','title'))
        item=dict(src='The mayor rejected the bill in 2027.',draft='2027年市长否决法案。',role='body',flags=[],why='正文')
        self.assertFalse(decide(item,'市长于2026年否决法案。')[0])
    def test_splits_no_loss(self):
        src='就连住在这里的人也说：“从前，大家都以为一切都会好起来。”'
        for sizes in ([7,18],[5,9,14],[20,8,1]):
            blocks=divide(src,sizes)
            self.assertEqual(''.join(blocks),src)
            self.assertTrue(all(blocks))
class Typography(unittest.TestCase):
    def test_moving_line_breaks_preserves_fixed_baselines(self):
        import linebreaks,typeset,spacing
        trials=[('昨日现场，共有43名队员参加活动。',190,'43名'),
                ('来访代表阿里·西蒙来到这里发表演讲。',145,'里·西'),
                ('预计有东北风。风速为每小时7至14英里。',160,'7至14英里')]
        for text,width,group in trials:
            b=dict(id=1,role='body',frame=[0,0,width,116],zh=text,
                   lines=[[0,y,width,y+19]for y in (0,32,63,93)],em=20)
            b['runs']=typeset.choose(b,20,b['frame'])
            original=copy.deepcopy(b)
            self.assertFalse(any(group in r[0]for r in b['runs']))
            saved=linebreaks.refine(b)
            spacing.apply(b,saved)
            self.assertTrue(any(group in r[0]for r in b['runs']))
            self.assertTrue(b['line_groups']['before']);self.assertFalse(b['line_groups']['after'])
            self.assertEqual([r[2:5]for r in original['runs']],[r[2:5]for r in b['runs']])
            self.assertEqual(text,''.join(r[0]for r in b['runs']))
            for j,r in enumerate(b['runs']):
                s,x,_,size,face,step,length=r
                deltas=b.get('tracking_applied',{}).get(str(j),[])
                drawn=typeset.measure(face,s)*size+step*(len(s)-1)-size*sum(v for _,v in deltas)/1000
                self.assertAlmostEqual(drawn,length,places=2)
                self.assertLessEqual(x+drawn,width+.003)
            if group=='43名':
                self.assertIn(0,saved)
                self.assertEqual(saved[0][0][0],text.index('，'))
            for key in ('retain','manual','auto_cell','table_label','drop','wrap','inline_label'):
                item=copy.deepcopy(original);item[key]=True
                self.assertFalse(linebreaks.refine(item))
                self.assertEqual(item['runs'],original['runs'])
            hard=copy.deepcopy(original);hard['zh']='\n'.join(r[0]for r in hard['runs'])
            self.assertFalse(linebreaks.refine(hard))
            self.assertEqual(hard['runs'],original['runs'])

    def test_rules_never_tighten_letters_or_numbers(self):
        import spacing,linebreaks
        for s in ('2023—24赛季','1948至1960年','40个','1,200人','七点钟。2024年'):
            self.assertFalse(spacing.tighten(s,.45))
        self.assertFalse(spacing.tighten('中文。中文。中文。中文。',.75))
        self.assertFalse(spacing.tighten('甲。It’s',.13))
        self.assertFalse(spacing.tighten('中文，英文',.286))
        pairs=spacing.tighten('涨幅为30%。今天《日报》头版有报道。',.52)
        self.assertEqual(sum(n for i,n in pairs),520)
        self.assertTrue(all(0<n<=285 for i,n in pairs))
        for text in ('2023—24赛季','7至14英里','1975至1979年'):
            cuts=linebreaks.hazards(text)
            self.assertEqual(cuts,{i:'range'for i in range(1,len(text))})

    def test_tracking_changes_only_inner_gaps(self):
        import spacing,typeset
        self.assertEqual(spacing.adjust('NHL',.15),[])
        self.assertEqual(spacing.adjust('2026年5月2日',.018),[])
        self.assertEqual(spacing.adjust('《日报》',0),[])
        self.assertEqual(spacing.adjust('“好。”',0),[[2,315]])
        self.assertEqual(spacing.adjust('It’s',0),[[2,620]])
        self.assertEqual(spacing.adjust("It's",0),[])
        text='他说：“新赛季从2027年开始。”'
        for face in ('Song','Strong','Hei','Sans'):
            for align in ('center','right','left'):
                width=typeset.measure(face,text)*20+3*(len(text)-1)
                b=dict(role='body',align=align,runs=[[text,10.,40.,20.,face,3.,width]])
                original=copy.deepcopy(b)
                spacing.apply(b)
                x,y,size,f,tracking,length=b['runs'][0][1:]
                moves=dict(b['tracking_applied']['0'])
                self.assertEqual(b['runs'][0][0],text)
                self.assertEqual([y,size,f,tracking],[40.,20.,face,3.])
                self.assertGreaterEqual(x,10.)
                self.assertLessEqual(x+length,10+width+.0011)
                bias=dict(center=.5,left=0,right=1)[align]
                self.assertAlmostEqual(x+bias*length,10+bias*width,places=2)
                self.assertLessEqual(max(150-v for v in moves.values()),158)
                self.assertAlmostEqual(length,width-size*sum(moves.values())/1000,places=2)
                pos=text.index('2027')
                self.assertEqual([150-moves[i] for i in range(pos,pos+3)],[25]*3)
                self.assertEqual(list(moves),sorted(i for i in moves if 0<=i<len(text)-1))
                once=copy.deepcopy(b);spacing.apply(b)
                self.assertEqual(b,once)
                for k in ('drop','auto_cell','table_label','retain','manual'):
                    block=dict(original,**{k:True})
                    expected=copy.deepcopy(block);spacing.apply(block)
                    self.assertEqual(block,expected)
        self.assertEqual(spacing.command(['0001','0002','0003'],[[0,315],[1,-38]]),'[<0001> 315 <0002> -38 <0003>] TJ')
        self.assertEqual(spacing.command(['0001','0002'],None),'<00010002> Tj')
        for wrong in [[[-1,5]],[[1,5]],[[0,5],[0,6]]]:
            with self.assertRaises(ValueError):spacing.command(['0001','0002'],wrong)

    def test_compressed_glyphs_have_room_in_all_four_fonts(self):
        # TrueType ink boundaries, since a font-wide bounding box does not
        # reflect white space on either side of a specific punctuation mark.
        import struct,spacing,itertools,typeset
        from typefaces import DEST
        for face in ('Song','Strong','Hei','Sans'):
            raw=(DEST/(face+'.ttf')).read_bytes()
            count=struct.unpack_from('>H',raw,4)[0]
            table={name:offset for name,_,offset,_ in struct.iter_unpack('>4sIII',raw[12:12+16*count])}
            em=struct.unpack_from('>H',raw,table[b'head']+18)[0]
            long=struct.unpack_from('>h',raw,table[b'head']+50)[0]
            def sidebearings(c):
                gid,advance=typeset.glyph(face,c)
                self.assertGreater(gid,0)
                a=struct.unpack_from('>I' if long else '>H',raw,table[b'loca']+gid*(4 if long else 2))[0]
                x,X=struct.unpack_from('>h2xh',raw,table[b'glyf']+a*(1 if long else 2)+2)
                return x/em,advance-X/em
            alphabet=spacing.STOPS+spacing.OPENS+spacing.CLOSES
            for a in spacing.STOPS+spacing.CLOSES:
                self.assertGreater(sidebearings(a)[1],.51,(face,a))
            for a in spacing.OPENS:
                self.assertGreater(sidebearings(a)[0],.51,(face,a))
            for a,b in itertools.product(alphabet,repeat=2):
                for _,v in spacing.adjust(a+b,0):
                    self.assertGreater(sidebearings(a)[1]+sidebearings(b)[0]-v/1000,.19,(face,a,b))
            for cp in range(65,256):
                b=chr(cp)
                if not spacing.APOSTROPHE.search('a’'+b):continue
                _,v=spacing.adjust('a’'+b,0)[0]
                self.assertGreater(sidebearings('’')[1]+sidebearings(b)[0]-v/1000,.01,(face,b))

    def test_tracking_survives_subsetting_and_both_readers(self):
        import typeset,spacing,export
        text='赛季结束，他说：“It’s Been Awful。”2026年11月12日。'
        lines=flow(text,'Song',16)
        self.assertTrue(any('2026年11月12日'in q for q in lines))
        f=dict(size=[620,230],blocks=[])
        for j,face in enumerate(('Song','Strong','Hei','Sans')):
            length=typeset.measure(face,text)*15+1.35*(len(text)-1)
            b=dict(id=j,zh=text,flags=[],role='body',runs=[[text,10,40+45*j,15,face,1.35,length]])
            spacing.apply(b)
            self.assertIn('tracking_applied',b)
            f['blocks'].append(b)
        used={};ordered=export.collect_text(f,used)
        with tempfile.TemporaryDirectory(dir=ROOT/'tmp') as temp:
            target=Path(temp)/'type.pdf'
            with fitz.open() as doc:
                page=doc.new_page(width=620,height=230)
                self.assertFalse(typeset.paint(page,f))
                self.assertEqual(page.read_contents().count(b'] TJ'),4)
                export.subset_save(doc,target,used)
            with fitz.open(target) as doc:self.assertEqual(export.read_overlay(doc[0]),ordered)
            with pdfium.PdfDocument(target)as pdf:
                pg=pdf[0];tp=pg.get_textpage()
                try:
                    actual=''.join(tp.get_text_range().split())
                    self.assertEqual(actual,''.join(ordered.split()))
                finally:tp.close();pg.close()

class Protection(unittest.TestCase):
    @unittest.skipUnless((issue/'project.json').is_file(), 'Private newspaper fixture not distributed')
    def test_compact_caption_labels_and_a_faint_dash(self):
        from project import original
        from ocr_spacing import normalize,lead_extent,unglue_lead
        with fitz.open(original(issue)) as doc:
            gray=cv2.cvtColor(pixels(doc[29]),cv2.COLOR_BGR2GRAY)
        items=read(issue/'small/030.json')['items'][177:182]
        original_text=copy.deepcopy(items)
        fixed,notes=normalize(items,gray)
        self.assertEqual(items,original_text)
        self.assertEqual(notes,{'0':'DRAFT DAY Arvell Reese with Coach John',
            '1':"DoMINANT DAY He was the team's first rook-",
            '4':'ie with three sacks in one game since 2018.'})
        for j in [0,1]:
            src,(l,t,r,d),_=items[j]
            ink=gray[t:d,l:r]
            self.assertEqual(lead_extent(ink)[0],2)
            self.assertEqual(unglue_lead(src,ink),fixed[j][0].rstrip('-'))
            self.assertEqual(unglue_lead('The newsletter lists McDonald today',ink),
                             'The newsletter lists McDonald today')
            self.assertIsNone(lead_extent(np.full_like(ink,255)))
        self.assertEqual(normalize(items,gray,len(items)),(items,{}))
        self.assertEqual(normalize(items,np.full_like(gray,255)),(items,{}))
        self.assertEqual(normalize(items[:4],gray)[0][1][0],notes['1'][:-1])
        doubled=items+[items[-1]]
        self.assertEqual(normalize(doubled,gray)[0][1][0],notes['1'][:-1])
        weak=copy.deepcopy(items);weak[4][2]=.59
        self.assertEqual(normalize(weak,gray)[0][1][0],notes['1'][:-1])
        self.assertEqual(normalize(items,gray,2)[1],{'4':notes['4']})

    @unittest.skipUnless((issue/'project.json').is_file(), 'Private newspaper fixture not distributed')
    def test_mixed_weight_keeps_baseline_and_order(self):
        from project import original
        from typeset import inline_weight
        with fitz.open(original(issue))as doc:
            img=pixels(doc[29])
        first=read(issue/'small/030.json')['items'][177][1]
        line='选秀日 阿维尔·里斯与主教练约翰·哈博'
        base=dict(role='caption',lines=[first],frame=[1070,3222,1474,3270],
                  runs=[[line,1070.5,3240.42,20.96,'Song',2.68,403.]])
        target=copy.deepcopy(base)
        inline_weight(target,img)
        self.assertEqual(target['inline_label']['text'],'选秀日')
        label,rest=target['runs']
        self.assertEqual([label[4],rest[4]],['Hei','Song'])
        self.assertEqual(label[0]+rest[0],line)
        self.assertEqual(label[2:4],rest[2:4])
        self.assertAlmostEqual(label[1]+label[6]+rest[5],rest[1],places=2)
        self.assertAlmostEqual(rest[1]+rest[6],1070.5+403.,places=2)
        for exception in ('manual','inverse','overprint','addition','table_label','auto_cell','wrap'):
            block=copy.deepcopy(base);block[exception]=True
            inline_weight(block,img)
            self.assertEqual(block['runs'],base['runs'])
        for missing in (True,False):
            block=copy.deepcopy(base)
            if not missing:block['runs'][0][0]=line.replace(' ','')
            inline_weight(block,np.full_like(img,255) if missing else img)
            self.assertNotIn('inline_label',block)

    def test_tiny_tips_only_on_plain_paper(self):
        from ink_edges import extend
        img=np.full((78,148,3),255,np.uint8)
        # A small ink island with a two-pixel end, a detached dot, and
        # an unrelated thick rectangle. Only the first should be finished.
        img[28:40,30:37]=42
        img[36:39,37:40]=42
        img[27:30,42:44]=0
        img[35:41,105:136]=0
        gray=cv2.cvtColor(img,cv2.COLOR_BGR2GRAY)
        fr=dict(blocks=[dict(id=1,role='credit',lines=[[12,24,37,42]])])
        mask=np.zeros_like(gray)
        mask[24:42,12:38]=255
        clear=np.zeros_like(gray)
        def run(src=img,page=fr,protected=clear,rules=clear):
            m=mask.copy()
            changes=extend(src,gray,page,m,protected,rules)
            self.assertTrue(np.all(m>=mask))
            self.assertFalse(m[:,42:].any())
            return m,changes
        m,hints=run()
        self.assertEqual(len(hints),1)
        self.assertEqual(hints[0][0]['ink'],6)
        self.assertTrue(m[36:39,38:40].all())
        stop=clear.copy();stop[38,39]=255
        self.assertFalse(run(protected=stop)[1])
        self.assertFalse(run(rules=stop)[1])
        self.assertFalse(run(page=dict(fr,method='原生文字'))[1])
        for key in ('retain','overprint','inverse','auto_cell','table_label','blend'):
            self.assertFalse(run(page=dict(blocks=[dict(fr['blocks'][0],**{key:True})]))[1])
        color=img.copy();color[:,:,0]=128
        self.assertFalse(run(src=color)[1])
        missing=img.copy();missing[:]=12
        self.assertFalse(run(src=missing)[1])

    def test_verified_thin_strip_stays_out_of_photo_and_serials(self):
        from plates import proof_margin
        mask=np.ones((55,90),np.uint8)*255
        edge=[33,29,38,30]
        b=dict(reviewed=True,lines=[[13,30,75,44]],proof_edges=[edge])
        page=dict(photos=[[20,8,70,30]],blocks=[b])
        def area(block=b,frame=page):
            p=mask.copy();proof_margin(mask,p,frame,block)
            return int((p==0).sum())
        self.assertEqual(area(),5)
        self.assertEqual(area(dict(b,reviewed=False)),0)
        self.assertEqual(area(dict(b,proof_edges=[[25,26,55,30]])),0)
        self.assertEqual(area(frame=dict(page,photos=[[20,8,70,38]])),0)
        self.assertEqual(area(frame=dict(page,preserve_boxes=[edge])),0)
        self.assertEqual(area(frame=dict(page,blocks=[b,dict(retain=True,lines=[edge])])),0)

    def test_deck_can_continue_in_indented_right_aligned_text(self):
        from layout import same_block
        def line(text,l,y,r=377,anchor=-1):
            return dict(t=text,b=[l,y,r,y+33],anchor=anchor,label='unassigned')
        group=[line('A festival of stories,',0,0),line('artists and music,',14,33),line('including premieres,',28,66)]
        last=line('plays and songs.',49,99)
        def check(z,rows=group,auto=True):return same_block(z,rows[-1],rows,21,[],continued=auto)
        self.assertTrue(check(last))
        self.assertFalse(check(last,auto=False))
        self.assertFalse(check(line('By ABEL WHITE',49,99)))
        self.assertFalse(check(line('A new subject',49,99)))
        self.assertFalse(check(line('plays and songs.',49,99,344)))
        self.assertFalse(check(last,group[:-1]+[line('A separate title.',28,66)]))
        self.assertFalse(check(last,[group[-1]]))
        self.assertFalse(check(line('plays and songs.',49,109,anchor=1)))

    @unittest.skipUnless((issue/'project.json').is_file(), 'Private newspaper fixture not distributed')
    def test_middle_of_imprint_requires_matching_glyphs_on_both_sides(self):
        from project import original
        from printed_credit import inside_line
        from layout import kept_rectangles
        f=read(issue/'frames/016.json')
        items=read(issue/'small/016.json')['items']
        f['preserve_boxes']=kept_rectangles(f,items)
        orig=next(b for b in f['blocks']if b['id']==41)
        with fitz.open(original(issue))as d:img=pixels(d[15])
        def examine(src=img,raw=items,frame=f,block=orig):
            b=copy.deepcopy(block);inside_line(src,dict(frame,blocks=[b]),raw)
            self.assertEqual(b['src'],block['src'])
            self.assertEqual(b['lines'],block['lines'])
            self.assertEqual(b['b'],block['b'])
            return b
        repaired=examine()
        self.assertEqual(repaired['transcript'],'ALYSSA SCHUKAR FOR THE NEW YORK TIMES')
        self.assertEqual(repaired['zh'],'摄影　ALYSSA SCHUKAR／纽约时报')
        stamp=repaired['verified_credit']
        self.assertIn(stamp['reference'],(14,83))
        self.assertGreater(stamp['similarity'],.93)
        x,y,X,Y=stamp['interior']
        for a,c in ((x,X),(1074,1101),(1141,1176)):
            changed=img.copy()
            changed[y:Y,a:c]=img[y:Y,a:c][:,::-1]
            result=examine(changed)
            self.assertNotIn('verified_credit',result)
            self.assertIn('图片署名待核',result['flags'])
        changed=img.copy();changed[y:Y,x:X]=255
        self.assertNotIn('transcript',examine(changed))
        self.assertNotIn('transcript',examine(frame=dict(f,photos=[stamp['interior']])))
        self.assertNotIn('transcript',examine(frame=dict(f,preserve_boxes=[stamp['interior']])))
        self.assertNotIn('transcript',examine(raw=items+[['OTHER',stamp['interior'],.95]]))
        self.assertNotIn('transcript',examine(raw=[[s,a,c if i in orig['ids']else .89]for i,(s,a,c)in enumerate(items)]))
        for props in (dict(manual=True),dict(retain=True),dict(reviewed=True),dict(overprint=True),dict(role='title'),dict(chain=[5,41])):
            self.assertNotIn('transcript',examine(block=dict(orig,**props)))
    def test_cutout_wrap_uses_shared_edge_only_beside_photo(self):
        from typeset import bounds
        from copy import deepcopy
        b=dict(role='body',em=20,overprint=True,rescued=True,b=[50,80,350,185],
               lines=[[73,80,347,100],[51,101,332,121],[51,122,318,142],
                      [51,143,304,163],[51,164,293,185]])
        untouched=deepcopy(b)
        def edges(q,photos):
            return bounds(q,[q],photos,800,900)[::2]
        photo=[[215,142,530,560]]
        self.assertEqual(edges(b,photo),[50.5,292.5])
        self.assertEqual(b,untouched)
        self.assertEqual(edges(dict(b,reviewed=True),photo),[50.5,349.5])
        self.assertEqual(edges(dict(b,rescued=False),photo),[50.5,349.5])
        self.assertEqual(edges(b,[[0,0,800,900]]),[50.5,349.5])
        self.assertEqual(edges(b,[[215,175,530,560]]),[50.5,349.5])
        self.assertEqual(edges(b,[[215,121,530,560]]),[50.5,292.5])
        # A short last line does not set the width of the whole paragraph.
        short=dict(b,lines=b['lines'][:-1]+[[51,164,115,185]])
        self.assertEqual(edges(short,[[215,121,530,560]]),[50.5,303.5])
        mirror=dict(b,lines=[[400-r,t,400-l,d]for l,t,r,d in b['lines']])
        self.assertEqual(edges(mirror,[[0,142,185,560]]),[107.5,349.5])
    @unittest.skipUnless((issue/'project.json').is_file(), 'Private newspaper fixture not distributed')
    def test_interrupted_words_cross_a_quote_only_with_strong_geometry(self):
        from project import original
        from translate import across_inset,across_pullquote
        with fitz.open(original(issue))as doc:
            def page(n):
                key=f'{n:03}.json'
                return arrange(pixels(doc[n-1]),read(issue/'small'/key)['items'],read(issue/'layout'/key)['items'],{})
            def item(f,i):return next(b for b in f['blocks'] if i in b['ids'])
            f=page(23);a,q=item(f,278),item(f,318)
            self.assertTrue(across_inset(a,q,f['blocks'],f['photos']))
            self.assertIn('their fortunes,',join_text([a['src'],q['src']]))
            self.assertFalse(across_inset(a,dict(q,indent=True),f['blocks'],f['photos']))
            self.assertFalse(across_inset(dict(a,src='An unrelated lead.'),q,f['blocks'],f['photos']))
            f=page(46);a,q=item(f,286),item(f,7)
            self.assertTrue(across_pullquote(a,q,f['blocks']))
            self.assertIn('licensed it in 2021',join_text([a['src'],q['src']]))
            self.assertFalse(across_pullquote(a,dict(q,src='A different story.'),f['blocks']))
            self.assertFalse(across_pullquote(a,q,f['blocks']+[dict(q,role='by',b=[458,1888,714,1932])]))
    @unittest.skipUnless((issue/'project.json').is_file(), 'Private newspaper fixture not distributed')
    def test_confirm_spacing_against_print_including_email(self):
        import ocr_spacing as sp
        from project import original
        with fitz.open(original(issue)) as doc:
            for n,k,phrase in [(11,86,'talk show on the La7'),(26,12,'Jumpy Wall'),(35,85,'from West'),
                (35,83,'1938. The'),(35,772,'TO NYTIMES@'),(40,318,'Salon Picasso')]:
                gray=cv2.cvtColor(pixels(doc[n-1]),cv2.COLOR_BGR2GRAY)
                text,box,conf=read(issue/'small'/f'{n:03}.json')['items'][k]
                repaired=sp.restore(text,gray,box)
                self.assertIn(phrase,repaired)
                self.assertEqual(''.join(text.split()),''.join(repaired.split()))
                self.assertEqual(sp.normalize([[text,box,conf]],gray,1)[1],{})
                self.assertEqual(sp.restore(text,np.full_like(gray,255),box),text)
        # A genuine mailbox beginning with TO must survive even in an address
        # listing. The printed ink must supply evidence of an actual gap.
        canvas=np.full((41,1150),255,np.uint8)
        address='SEND BY EMAIL TONYSMITH@EXAMPLE.COM'
        cv2.putText(canvas,address,(1,31),cv2.FONT_HERSHEY_SIMPLEX,1,0,2,cv2.LINE_AA)
        self.assertEqual(sp.restore(address,canvas,[0,0,1150,41]),address)
    @unittest.skipUnless((issue/'project.json').is_file(), 'Private newspaper fixture not distributed')
    def test_photo_titles_only_use_empty_paper(self):
        from page_regions import margin_headlines
        from project import original
        from layout import area,inter
        with fitz.open(original(issue))as doc:
            for n,expected in [(6,[3,4]),(19,[3]),(49,[])]:
                img=pixels(doc[n-1]);key=f'{n:03}.json'
                items=read(issue/'small'/key)['items']
                layout=read(issue/'layout'/key)['items']
                frame=arrange(img,items,layout,{})
                titles=[b for b in frame['blocks']if b.get('margin_title')]
                self.assertEqual([i for b in titles for i in b['ids']],expected)
                if not titles:continue
                b=titles[0];x,y,X,Y=b['b']
                self.assertFalse(b['lines']);self.assertTrue(b['addition'])
                self.assertFalse(any(area(inter(b['b'],a))for a in frame['photos']))
                paper=cv2.cvtColor(img,cv2.COLOR_BGR2GRAY)
                self.assertGreater(int(paper[y:Y,x:X].min()),204)
                args=(items,layout,[q for q in frame['blocks']if q!=b],frame['preserved']+[[j,'图片与图表'] for j in expected])
                again=lambda rule:margin_headlines(paper,*args,rule,frame['base'])[0]
                self.assertFalse(again({'extra':[dict(b=b['b'])]}))
                self.assertTrue(again({}))
                paper[y:Y,x:X]=23
                self.assertFalse(again({}))
    @unittest.skipUnless((issue/'project.json').is_file(), 'Private newspaper fixture not distributed')
    def test_market_heads_need_a_matching_peer(self):
        from page_regions import boundary_labels
        from project import original
        items=read(issue/'small/026.json')['items'];layout=read(issue/'layout/026.json')['items']
        with fitz.open(original(issue))as doc:gray=cv2.cvtColor(pixels(doc[25]),cv2.COLOR_BGR2GRAY)
        self.assertEqual(boundary_labels(gray,items,layout,{}),{114,276,307,308,309,310})
        self.assertFalse(boundary_labels(gray,[items[276]],layout,{}))
        self.assertFalse(boundary_labels(gray,[items[310],items[306]],layout,{}))
        self.assertFalse(boundary_labels(gray,items,[a for a in layout if a[0]=='image'],{}))
    def test_index_and_numbered_sections_stay_in_their_own_cells(self):
        from layout import isolate_fields
        rows=[dict(b=[x,y,x+88,y+16],t=s,conf=.96)
            for x,y,s in [(100,700,'King, Sarah'),(241,701,'Pond, Alex'),
                         (101,721,'Lee, Juan'),(243,720,'Hall, Paula'),
                         (100,91,'2 FILM'),(100,164,'3 TELEVISION'),(235,60,'An ordinary caption')]]
        isolate_fields(rows,1540,2260,18)
        self.assertEqual([q.get('field')for q in rows],['index']*4+['section']*2+[None])
        self.assertEqual(literal('2 FILM','rubric'),'2　电影')
        self.assertIsNone(literal('2 FILM','body'))
        lone=[dict(b=[120,500,211,520],t='Welcome, Mary',conf=.99)]
        isolate_fields(lone,1540,2260,18)
        self.assertNotIn('field',lone[0])
    @unittest.skipUnless((issue/'project.json').is_file(), 'Private newspaper fixture not distributed')
    def test_suspected_missing_credit_is_never_painted_blindly(self):
        from page_regions import unanswered_regions
        from project import original
        from input_pdf import fix_residue
        from unittest.mock import patch
        with fitz.open(original(issue))as doc:img=pixels(doc[41])
        gray=cv2.cvtColor(img,cv2.COLOR_BGR2GRAY)
        items=read(issue/'small/042.json')['items'];layout=read(issue/'layout/042.json')['items']
        frame=arrange(img,items,layout,{})
        self.assertEqual(frame['gaps'],[dict(label='图片署名或图注',b=[462,3050,843,3069])])
        box=frame['gaps'][0]['b']
        self.assertFalse(unanswered_regions(gray,items,layout,[box],{},frame['base']))
        self.assertFalse(unanswered_regions(gray,items,layout,frame['photos'],{'extra':[dict(b=box)]},frame['base']))
        for certainty,ok in [(.97,True),(.35,False)]:
            with patch('input_pdf.lines',return_value=[['PHOTO AGENCY',[34,31,781,63],certainty]]) as retry:
                hits=fix_residue(None,img,frame,items,[box])
                retry.assert_called_once()
                self.assertEqual(bool(hits),ok)
                if ok:self.assertFalse(unanswered_regions(gray,items+hits,layout,frame['photos'],{},frame['base']))
    def test_checked_photo_edges_need_an_actual_gap(self):
        from plates import align_edges
        def sample():
            img=np.full((220,1080,3),255,dtype='uint8')
            img[15:105,14:425]=[19,37,66]
            img[110:119,41:223:4]=12
            img[110:119,42:223:4]=12
            line=[40,105,225,122]
            b=dict(role='credit',src='AN ARTIST / PHOTO SERVICE',id=1,em=17,b=line,lines=[line])
            f=dict(photos=[[14,15,425,112]],blocks=[b],base=17)
            return img,f,b
        img,fr,b=sample()
        align_edges(img,fr)
        self.assertTrue(b.get('overprint'))
        self.assertGreaterEqual(b['b'][1],106)
        layer=change_mask(img,fr)
        self.assertFalse(np.any(layer[:105,:,3]))
        self.assertTrue(np.all(layer[110:119,41:223,3]))
        img,fr,b=sample()
        img[105:111,40:225]=[23,25,58]
        align_edges(img,fr)
        self.assertFalse(b.get('overprint'))
        self.assertFalse(change_mask(img,fr)[:112,:,3].any())
    @unittest.skipUnless((issue/'project.json').is_file(), 'Private newspaper fixture not distributed')
    def test_boxed_year_and_plain_year(self):
        from page_regions import graphic_prefix
        from project import original
        with fitz.open(original(issue))as doc:
            gray=cv2.cvtColor(pixels(doc[17]),cv2.COLOR_BGR2GRAY)
        b=next(b for b in read(issue/'frames/018.json')['blocks'] if b['src']=='2026Election')
        ordinary=copy.deepcopy(b)
        graphic_prefix(b,gray)
        self.assertEqual(b['kept_prefix'],'2026')
        self.assertEqual(b['src'],'Election')
        self.assertLess(b['prefix_box'][2],b['lines'][0][0])
        graphic_prefix(ordinary,np.full_like(gray,245))
        self.assertNotIn('kept_prefix',ordinary)
        self.assertEqual(ordinary['src'],'2026Election')
    def test_forecast_terms_leave_narrative_and_nonmatching_labels_alone(self):
        from weather_tables import forecast_term
        label=dict(src='NORMAL to date for the season',auto_cell='度日数',zh='本季正常',context='Heating degree days')
        self.assertEqual(forecast_term(label),'采暖季同期常年值')
        self.assertEqual(forecast_term(dict(label,context='Cooling Degree Days',src='Season-to-date normal')),'制冷季同期常年值')
        self.assertEqual(forecast_term(dict(label,src='Normal for the year to date')),'本年同期常年值')
        for update in [dict(context=''),dict(retain=True),dict(auto_cell='地名'),dict(auto_cell=''),
                       dict(src='Normal to date for the season so far'),dict(src='Below normal to date')]:
            self.assertIsNone(forecast_term(dict(label,**update)))
        station=dict(src='Cape Inlet',auto_cell='潮汐站',zh='海角入口')
        self.assertEqual(forecast_term(station),'海角水道')
        for update in [dict(src='Inlet'),dict(zh='海角湾口'),dict(auto_cell='地名'),dict(zh='入口'),dict(retain=True)]:
            self.assertIsNone(forecast_term(dict(station,**update)))
    @unittest.skipUnless((issue/'project.json').is_file(), 'Private newspaper fixture not distributed')
    def test_table_labels_are_scoped_to_forecasts(self):
        from weather_tables import promote,fixed
        self.assertIsNone(fixed('Reading'))
        self.assertEqual(fixed('Sun rise'),'日出')
        self.assertNotEqual(literal('Trace','body'),literal('Trace','weather'))
        items=read(issue/'small/036.json')['items']
        layout=read(issue/'layout/036.json')['items']
        kept=read(issue/'frames/036.json')['preserved']
        mask=np.zeros((5,10),dtype='uint8')
        self.assertEqual(promote(mask,items,layout,kept,{'reserved_tables':True}),([],kept))
        empty=[['Cloudy',b,conf]for _,b,conf in items]
        self.assertEqual(promote(mask,empty,layout,kept,{}),([],kept))
        charts=[['image',b,s]for k,b,s in layout if k=='table']
        self.assertEqual(promote(mask,items,layout+charts,kept,{}),([],kept))
    @unittest.skipUnless((issue/'project.json').is_file(), 'Private newspaper fixture not distributed')
    def test_clipped_credit_retry_protects_other_print(self):
        from unittest.mock import patch
        from project import original
        from input_pdf import uncovered,clipped_lines,retry_clipped,unfinished_lines
        fr=read(issue/'frames/048.json')
        items=read(issue/'small/048.json')['items']
        with fitz.open(original(issue))as doc:img=pixels(doc[47])
        suspects=uncovered(img,fr)
        opts=clipped_lines(fr,items,suspects)
        self.assertEqual(len(opts),1);i,pos,box,suffix=opts[0]
        self.assertTrue(suffix);self.assertEqual(items[i][0],'JOHN KOBAL FOUNDATION/GET')
        tag=unfinished_lines(fr,items,suspects)
        self.assertEqual(len(tag),1)
        self.assertEqual((tag[0]['label'],tag[0]['b']),('行尾文字',box))
        self.assertEqual(unfinished_lines(dict(fr,gaps=tag),items,suspects),[])
        self.assertEqual(unfinished_lines(fr,items,suspects,len(items)),[])
        self.assertFalse(clipped_lines(fr,items,suspects,len(items)))
        inside=dict(fr,photos=fr['photos']+[suspects[pos]])
        self.assertFalse(clipped_lines(inside,items,suspects))
        actual='JOHN KOBAL FOUNDATION/GETTY IMAGES'
        for text,confidence,width,ok in [(actual,.96,691,True),('TY IMAGES',.99,166,False),
                (actual,.76,691,False),(actual,.99,410,False),(actual.replace('JOHN','JON'),.99,691,False)]:
            with patch('input_pdf.lines',return_value=[[text,[32,32,width+32,67],confidence]]) as reader:
                result,left=retry_clipped(None,img,fr,items,suspects)
                reader.assert_called_once()
                self.assertEqual(len(left),len(suspects)-int(ok))
                self.assertEqual(bool(result),ok)
                if ok:self.assertEqual(result[i],[actual,box,confidence])
                self.assertEqual(items[i][0],'JOHN KOBAL FOUNDATION/GET')
    @unittest.skipUnless((issue/'project.json').is_file(), 'Private newspaper fixture not distributed')
    def test_imprint_repair_needs_known_type_and_the_same_pixels(self):
        import printed_credit as pc
        from project import original
        from input_pdf import unfinished_lines,uncovered
        from layout import kept_rectangles
        from plates import align_edges
        examples=read(ROOT/'tests/evidence/credit-review.json')['items']
        self.assertEqual(len(examples),5)
        with fitz.open(original(issue))as src:
            for record in examples:
                n=record['page'];name=f'{n:03}.json'
                p=src[n-1];img=pixels(p);gray=cv2.cvtColor(img,cv2.COLOR_BGR2GRAY)
                fr=read(issue/'frames'/name)
                items=read(issue/'small'/name)['items']
                fr['preserve_boxes']=kept_rectangles(fr,items)
                align_edges(img,fr)
                hints=unfinished_lines(fr,items,uncovered(img,fr))
                hint=next(q for q in hints if q['block']==record['block'])
                b=next(q for q in fr['blocks'] if q['id']==hint['block'])
                pick=pc.match(gray,items,fr,b,hint)
                self.assertIsNotNone(pick)
                self.assertEqual(pick['transcript'],record['full'])
                self.assertNotIn(pick['reference'],b['ids'])
                def denied(mask=gray,page=fr,block=b,raw=items):
                    self.assertIsNone(pc.match(mask,raw,page,block,hint))
                # Same words in the input alone never authorize replacement.
                x,y,X,Y=hint['fragment']
                missing=gray.copy();missing[y:Y,x:X]=255
                denied(missing)
                reversed_text=gray.copy();reversed_text[y:Y,x:X]=gray[y:Y,x:X][:,::-1]
                denied(reversed_text)
                denied(page=dict(fr,photos=fr['photos']+[hint['fragment']]))
                denied(page=dict(fr,preserve_boxes=[hint['fragment']]))
                denied(block=dict(b,retain=True))
                denied(block=dict(b,manual=True))
                denied(block=dict(b,role='title'))
                denied(block=dict(b,chain=[1,2]))
                denied(raw=[[s,r,c if i in b['ids'] else .72]for i,(s,r,c) in enumerate(items)])
                # A user's translation takes precedence even after extending the box.
                changed=dict(b,reviewed=True,zh='保留校订',transcript='手改原文')
                pc.apply(changed,pick)
                self.assertEqual((changed['zh'],changed['transcript']),('保留校订','手改原文'))
                self.assertEqual(pc.resolve(img,fr,items,[hint]),[])
                self.assertEqual(b['src'],record['src'])
                self.assertEqual((b['transcript'],b['lines']),(record['full'],[hint['b']]))
                self.assertNotIn(hint['block'],[g['block'] for g in unfinished_lines(fr,items,uncovered(img,fr))])

    @unittest.skipUnless((issue/'project.json').is_file(), 'Private newspaper fixture not distributed')
    def test_printed_word_spaces_use_pixels_and_preserve_raw_text(self):
        import ocr_spacing
        from project import original
        # Read small source crops from cached coordinates. Never call OCR.
        wanted={3:{160:'10065 | 646.893.1398'},4:{178:'of power'},12:{34:'limited number of'},
                15:{470:'workplace discrimination law'},20:{59:"knows i'm",320:"the stories i"},
                49:{10:'30 grams',19:'Piana Baby'}}
        with fitz.open(original(issue))as doc:
            for n,expected in wanted.items():
                items=read(issue/'small'/f'{n:03}.json')['items']
                gray=cv2.cvtColor(pixels(doc[n-1]),cv2.COLOR_BGR2GRAY)
                for k,phrase in expected.items():
                    data=[items[k]];before=copy.deepcopy(data)
                    updated,changes=ocr_spacing.normalize(data,gray)
                    self.assertIn(phrase,updated[0][0],(n,k))
                    self.assertEqual(data,before)
                    if (n,k)==(20,320):self.assertFalse(changes)
                    self.assertEqual(ocr_spacing.normalize(data,gray,1),(data,{}))
        white=np.full((20,450),255,np.uint8)
        for raw in ('instrumentation','Hawaii','oceanographic','Intergovernmental','abc123o grams',
                    '20.3o grams','NY 10065123.456.7890','3o designs','Case: 10065646.893.1398'):
            self.assertEqual(ocr_spacing.restore(raw,white,[0,0,450,20]),raw)
        row=dict(ids=[0,1],src='A low-ered threshold for low-income households.')
        ocr_spacing.fix_line_hyphens(dict(blocks=[row]),[['A low-'],['ered threshold for low-income households.']])
        self.assertEqual(row['src'],'A lowered threshold for low-income households.')
    def test_open_file_publishes_new_revision(self):
        from unittest.mock import patch
        import export
        with tempfile.TemporaryDirectory(dir=ROOT/'tmp') as d:
            dest=Path(d);work=dest/'sample'
            temp=dest/'draft.pdf';temp.write_bytes(b'new')
            previous=dest/'book.pdf';previous.write_bytes(b'reading now')
            other=dest/'book（修订 2）.pdf';other.write_bytes(b'other file')
            store(work/'project.json',dict(out=previous.name))
            def locked(a,b):
                if b==previous:raise PermissionError('in use')
                a.replace(b)
            with patch.object(export,'OUTPUT',dest),patch.object(export,'replace_with_retry',locked):
                with self.assertRaises(PermissionError):export.publish(temp,previous,work,False)
                new=export.publish(temp,previous,work)
            self.assertEqual(previous.read_bytes(),b'reading now')
            self.assertEqual(other.read_bytes(),b'other file')
            self.assertEqual(new.read_bytes(),b'new')
            self.assertEqual(new.name,'book（修订 3）.pdf')
            self.assertEqual(read(work/'project.json')['out'],new.name)
    def test_decimals_dates_and_latin(self):
        for t,word in [('初步估计增长0.35%，约为原来的两倍。','0.35%'),('球场共有17,205名观众。','17,205'),
                       ('他的儿子于2026年7月1日离开。','2026年'),('该公司的名称为Imperia，地址见下。','Imperia')]:
            for w in range(6,17):
                rows=flow(t,'Song',w,1.18)
                self.assertEqual(''.join(rows),t)
                self.assertTrue(any(word in row for row in rows),rows)
                self.assertFalse(any(row[0]in '，。%；'for row in rows),rows)
    def test_contacts_and_dates_move_as_groups(self):
        for token in ('2026年11月12日','1-800-458-5522','(607) 255-1111','nytimes.com/video',
                      'nyt@example.com','18:22','1200万美元','25个基点','0.5个百分点'):
            text='请在这里核实原文中的'+token+'和相关记录。'
            rows=flow(text,'Song',14,0)
            self.assertTrue(any(token in row for row in rows),(token,rows))
            self.assertEqual(''.join(rows).replace(' ',''),text.replace(' ',''))
        link='https://example.com/some-long-address/123'
        self.assertEqual(''.join(flow(link,'Sans',6)),link)
        self.assertGreater(len(flow(link,'Sans',6)),2)
    def test_embedded_heading(self):
        b=dict(zh='分栏标题\n正文从第二行开始，单独选用正文字体。',role='body',flags=[],heading_lines=1,
               lines=[[0,0,270,28],[0,35,270,55],[0,56,230,76]],em=20)
        runs=choose(b,20,[0,0,270,76])
        self.assertEqual(runs[0][4],'Strong')
        self.assertEqual(runs[-1][4],'Song')
        self.assertEqual(''.join(x[0]for x in runs),b['zh'].replace('\n',''))
    def test_announcement_separates_centred_heading_and_unbroken_address(self):
        b=dict(zh='立足校园放眼世界\n为全校师生开通\n《纽约时报》数字版\nnytimes.com/oncampus',role='body',
            heading_lines=2,tail_lines=1,lines=[[0,a,220,d]for a,d in zip([0,32,63,95,118,142],[32,63,95,118,142,164])],
            face='Sans',em=23,align='center')
        lines=choose(b,21,[0,0,220,164])
        self.assertEqual([x[4]for x in lines],['Strong','Strong','Sans','Sans','Hei'])
        self.assertEqual(lines[-1][0],'nytimes.com/oncampus')
        for row in lines:self.assertAlmostEqual(row[1]+row[-1]/2,110,places=2)
    def test_no_artificial_last_word_or_changed_tokens(self):
        from typeset import rebalance_end,short_ending
        text='案件发回下级法院进一步审理。2022年双方达成和解，国会最终拿到的文件范围也缩小了。官司一拖，特朗普也就没在2020年大选前披露这些材料。'
        block=dict(id=1,zh=text,role='body',em=20,lines=[[0,22*j,305,22*j+19]for j in range(7)])
        box=[0,0,305,151]
        old=choose(dict(block,_legacy_wrap=True),20,box)
        fixed=choose(block,20,box)
        self.assertTrue(short_ending(old[-1][0]))
        self.assertFalse(short_ending(fixed[-1][0]))
        self.assertEqual(''.join(x[0]for x in fixed),text)
        self.assertGreaterEqual(fixed[0][3],old[0][3]*.995)
        for token in ('2026年11月12日','Test Org','1200万美元','19:38','nytimes.com/info','48.7%'):
            text='这次公布的内容包括'+token+'等。'
            rows=rebalance_end(text,[text[:-2],text[-2:]],'Song',22,0)
            self.assertEqual(''.join(rows).replace(' ',''),text.replace(' ',''))
            if token!='Test Org':self.assertTrue(any(token in r for r in rows))
        block.update(zh='嘉宾\n对')
        self.assertEqual([r[0]for r in choose(block,20,box)],['嘉宾','对'])
    def test_inset_labels_do_not_displace_or_obscure_the_article(self):
        from typeset import compose
        from export import geometry
        cases=[
            ('body',22,'清晨会有短时降雨，午后有雷暴。到了傍晚，天气会逐渐转晴。'*3,
             [[182,0,366,20],[5,27,359,50]]+[[4,51+i*23,368,69+i*23]for i in range(5)],
             [5,2,65,20],'今天','around'),
            ('title',96,'在艺术博物馆举办年度艺术作品展览会开幕晚宴',
             [[0,0,803,103],[1,148,665,244],[8,231,614,311]],
             [10,100,308,152],'慈善募捐','split'),
            ('title',155,'人物 · 地点 · 物件',[[0,0,1011,155]],
             [333,132,528,152],'本期亮点','band')]
        for role,em,text,lines,label,brief,expected in cases:
            with self.subTest(expected=expected):
                main=dict(id=7,src='Features',zh=text,role=role,em=em,align='center'if role=='title'else'left',
                          lines=lines,b=[0,0,max(q[2]for q in lines),lines[-1][-1]])
                side=dict(id=2,src='This issue',zh=brief,role='rubric',em=label[3]-label[1],lines=[label],b=label)
                fr=dict(base=21,size=[1140,430],blocks=[main,side],photos=[])
                compose(fr)
                self.assertEqual(main.get('wrap'),expected)
                self.assertEqual(geometry(fr)[1],[])
                self.assertEqual(''.join(z[0]for z in main['runs']).replace(' ',''),text.replace(' ',''))
                self.assertEqual(side['runs'][0][0],brief)
                if expected=='around':self.assertAlmostEqual(main['runs'][0][1],lines[0][0])
                original=copy.deepcopy(main['runs'])
                fr['blocks'].reverse()
                compose(fr)
                self.assertEqual(original,main['runs'])
    def test_short_line_stays_inside_verified_empty_space(self):
        from typeset import compose
        from export import geometry
        img=np.full((250,560,3),254,np.uint8)
        def layout(img,photos):
            top=dict(id=1,src='continued.',zh='这件事仍无定论。',role='body',em=20,
                     lines=[[10,10,65,32]],b=[10,10,65,32])
            neighbours=[dict(id=i,src='more',zh='另一段文字。',role='body',em=20,
                             lines=[[10,t,r,t+20],[10,t+23,r-40,t+43]],b=[10,t,r,t+43])
                        for i,t,r in [(2,50,250),(3,120,223)]]
            fr=dict(base=21,size=[560,250],blocks=[top,*neighbours],photos=photos)
            compose(fr,img)
            self.assertEqual([],geometry(fr)[1])
            self.assertEqual(top['b'],top['lines'][0])
            return top
        wide=layout(img,[])
        self.assertTrue(wide['extended'])
        self.assertNotIn('字号偏小',wide['flags'])
        self.assertLessEqual(wide['frame'][2],223)
        self.assertLess(layout(img,[[83,0,270,38]])['frame'][2],83)
        img[0:37,80:83]=0
        self.assertLess(layout(img,[])['frame'][2],80)
        img[0:36,65:90]=(200,185,30)
        constrained=layout(img,[])
        self.assertFalse(constrained.get('extended'))
        self.assertIn('字号偏小',constrained['flags'])
    def test_reverse_and_color(self):
        for bg,ink,expect in [((122,41,13),(255,255,255),True),((228,218,155),(0,0,0),False),((240,240,240),(0,0,0),False)]:
            img=np.full((110,430,3),bg,dtype=np.uint8)
            cv2.putText(img,'PAPER',(20,76),cv2.FONT_HERSHEY_SIMPLEX,2,ink,4)
            frame={'base':27,'photos':[],'blocks':[dict(lines=[[12,23,241,84]])]}
            layer=change_mask(img,frame)
            self.assertIs(frame['blocks'][0]['inverse'],expect)
            self.assertEqual(list(layer[55,91]),list(bg)+[255])
            json.dumps(frame)
    def test_independent_page_masks(self):
        img=np.full((350,350,3),255,dtype=np.uint8)
        with fitz.open()as pdf:
            for y in (95,210):
                page=pdf.new_page(width=350,height=350)
                page.draw_rect(page.rect,fill=(0,0,0))
                fr={'base':21,'photos':[],'blocks':[dict(lines=[[25,20,220,60],[75,y,230,y+32],[25,270,220,310]])]}
                erase(page,img,fr)
            data=pdf.tobytes(garbage=3,deflate=True)
        with pdfium.PdfDocument(data)as check:
            for i in range(2):
                page=check[i];bmp=page.render()
                try:
                    im=bmp.to_numpy()
                    self.assertGreater(int(im[[109,224][i],127].min()),246)
                    self.assertLess(int(im[[224,109][i],127].max()),8)
                finally:bmp.close();page.close()
    @unittest.skipUnless((ROOT/'tests/evidence/mixed-layout.json').is_file(), 'Private newspaper fixture not distributed')
    def test_scan_vs_photo(self):
        import fixtures
        tmp=tempfile.TemporaryDirectory(dir=ROOT/'tmp')
        self.addCleanup(tmp.cleanup)
        fixture=Path(tmp.name)/'mixed.pdf'
        fixtures.make(fixture)
        records=read(ROOT/'tests/evidence/mixed-layout.json')['pages']
        with fitz.open(fixture) as doc:
            for n in [2,3,5]:
                img=pixels(doc[n-1]);h,w=img.shape[:2]
                items=records[n-1]['small']['items']
                box=[1514,267,2675,1580] if n==3 else [0,0,w,h]
                frame=arrange(img,items,[['image',box,.98]])
                text=' '.join(r['src'] for r in frame['blocks'])
                if n==5:self.assertFalse(text);continue
                if n==2:
                    self.assertIn('The Scanned Edition',text)
                    self.assertIn('12 pages',text)
                    self.assertIn('did not approve',text)
                    self.assertIn('415',text)
                    self.assertIn('2027',text)
                    self.assertFalse(any('HOBA' in b['src']for b in frame['blocks']))
                    self.assertFalse(arrange(img,items,[['image',box,.98],['chart',box,.82]])['blocks'])
                else:
                    self.assertIn('Why Friday',text)
                    self.assertIn('The translation team',text)
                    self.assertIn('before most people',text)
                    self.assertIn('same date',text)
            lookup=records[0]['frames']
            self.assertEqual(infer_block(lookup,[318,177,1771,330],'A City Reads in Two Languages')['role'],'title')
    def test_standalone_contact_and_logo_remain_on_paper(self):
        from page_regions import independent_label,wordmarks
        def mark(s,b=(30,55,240,77),k='body'):
            return dict(src=s,b=b,ids=[1],em=b[3]-b[1],role=k)
        def why(s):return independent_label(mark(s),[],[],1500,2800)
        self.assertEqual(why('Example.org 1-800-555-0181'),'网址')
        self.assertFalse(why('Visit example.org to see the details.'))
        self.assertFalse(why('A new novel by the author of Example.org'))
        self.assertFalse(why('Climate of Change'))
        m=mark('The Journal',[119,260,240,277],'small')
        self.assertFalse(independent_label(m,[m],[],1500,2800))
        self.assertEqual(independent_label(m,[m,mark('By ANNE ROSE',[78,237,281,259],'by')],[],1500,2800),'署名单位')
        items=[('WEEKLY NEWS, NOVEMBER 14',[600,30,949,53],.95),
               ('TheSchoolof',[160,160,330,190],.96),('Weekly News',[160,194,499,224],.96)]
        big=[['image',[10,100,1410,2700],.99]]
        self.assertEqual(wordmarks(items,big,1500,2800).get(1),'报头标识')
        items[2]=('Different Name',[160,194,499,224],.96)
        self.assertNotIn(1,wordmarks(items,big,1500,2800))
    def test_all_lines_accounted(self):
        frame=dict(raw_count=3,blocks=[dict(ids=[1,0],zh='示例')],preserved=[[2,'图表']])
        check_accounting(frame)
        frame['preserved']=[[0,'图表']]
        with self.assertRaises(ValueError):check_accounting(frame)
    def test_abort_does_not_replace(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'tmp') as d:
            tmp=Path(d);src=tmp/'source.pdf';out=tmp/'edition.pdf'
            with fitz.open()as pdf:
                pdf.new_page(width=250,height=390)
                pdf.new_page(width=310,height=370)
                pdf.save(src)
            for j,page in enumerate([[875,1365],[1085,1295]],1):
                store(tmp/'zh'/f'{j:03}.json',dict(size=page,raw_count=0,preserved=[],base=14,photos=[],blocks=[]))
                store(tmp/'print'/f'{j:03}.json',{'status':'previous'})
            out.write_bytes(b'last verified edition')
            store(tmp/'audit.json',{'edition':'previous'})
            state=[]
            with self.assertRaises(InterruptedError):
                build(src,tmp,out,progress=lambda i,n:state.append(i),stop=lambda:len(state)>=1)
            self.assertEqual(state,[1])
            self.assertEqual(out.read_bytes(),b'last verified edition')
            self.assertEqual(read(tmp/'audit.json'),{'edition':'previous'})
            self.assertEqual(read(tmp/'print/001.json'),{'status':'previous'})
            self.assertFalse(list(tmp.glob('*.part.pdf')))
            self.assertFalse(list(tmp.glob('index-*')))
if __name__=='__main__':
    (ROOT/'tmp').mkdir(exist_ok=True)
    unittest.main(verbosity=2)
