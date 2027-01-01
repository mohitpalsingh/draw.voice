"""Public, injected wrong-model and positive contrasts; no inference or speech scores."""
import json
import unittest

from drawvoice.board import Board, Rejected
from drawvoice.experiment_d import MissingNodeLabel, compile_reply, is_label_reply


class EditAuthority(unittest.TestCase):
    def setUp(self):
        self.board=Board()
        for label in ("Client","Journal"):
            _,doc=self.propose("Draw a box named "+label,"BOX "+label)
            self.board.apply(doc)

    def propose(self,text,command):
        return compile_reply(text,json.dumps({"command":command}),self.board)

    def rejects(self,text,command):
        before=self.board.snapshot(),list(self.board.history),list(self.board.redo_history)
        with self.subTest(text=text,command=command),self.assertRaises(Rejected):
            self.propose(text,command)
        self.assertEqual((self.board.snapshot(),self.board.history,self.board.redo_history),before)

    def single(self,text,command,**expected):
        with self.subTest(text=text):
            _,doc=self.propose(text,command)
            self.assertEqual(len(doc["ops"]),1)
            for key,value in expected.items():
                self.assertEqual(doc["ops"][0][key],value)

    def test_request_not_presence_opinion_or_exclusion(self):
        for text in ("Do we already have a box named CPU?", "There is a CPU box on the diagram.",
                     "I love the CPU box.", "Draw something other than a CPU box.",
                     "Show me the existing CPU box.", "Could you tell me about the CPU box?",
                     "Was the CPU box drawn?", "Explain how to draw a box named CPU",
                     "I want to know whether a CPU box exists", "I would like to know which box is called CPU.",
                     "I'd like confirmation that there's a box called CPU",
                     "Can I get the history for a CPU box?",
                     "What I need is documentation of a box called CPU",
                     "Draw a CPU box this Friday", "Draw a CPU box, with a custom border",
                     'She asked “draw a CPU box”.',
                     "Could you describe a box called CPU?", "Could you draw a box named CPU later?"):
            self.rejects(text,"BOX CPU")
        for text in ("Could I have a box named CPU?", "I'd love a little CPU rectangle.",
                     "Use CPU as the label for a new box", "What I want is a box labeled CPU",
                     "Please sketch a little box for CPU.", "Draw a CPU box, please.",
                     "For this diagram, draw a box named CPU", "On the canvas, draw a box named CPU",
                     "Would you mind drawing a box labeled CPU?"):
            self.single(text,"BOX CPU",op="add",label="CPU",instances=1)
        self.rejects("I like the CPU stack.","STACK CPU")
        self.single("Could I get a stack named CPU?","STACK CPU",instances=3)

    def test_direction_paths_and_control_polysemy(self):
        for text in ("Please draw an arrow starting at Client and ending at Journal",
                     "Draw an arrow that should run out of Client and terminate at Journal",
                     "Run one connector from Client to Journal",
                     "Draw an arrow terminating at Journal and starting at Client",
                     "A one-way link should run out of Client, ending at Journal",
                     "The connector should run out of Client and end at Journal",
                     "From Client to Journal, draw an arrow",
                     "Have a directed arrow start at Client and finish at Journal",
                     "Give Client an arrow pointing at Journal"):
            self.single(text,"CONNECT Client -> Journal",op="connect",**{"from":"n1","to":"n2"})
            self.rejects(text,"CONNECT Journal -> Client")
        for text in ("Run my script and draw an arrow from Client to Journal",
                     "Draw an arrow from Client to Journal then run it",
                     "An arrow between Client and Journal", "Connect Client and Journal",
                     "Draw an arrow starting at Client and starting at Journal",
                     "Would you explain the arrow from Client to Journal?",
                     "Is there a connection from Client to Journal?",
                     "Could you show why an arrow goes from Client to Journal?",
                     "Connect a mock of Client to Journal",
                     "Client doesn't send data to Journal", "Client could send to Journal",
                     "Could you change the arrow from Client to Journal?",
                     "Show me the existing connection from Client to Journal"):
            self.rejects(text,"CONNECT Client -> Journal")

    def test_new_caption_stays_on_the_new_arrow(self):
        self.single("Add a new arrow from Client to Journal with the caption high tide",
                    "CONNECT Client -> Journal : high tide",label="high tide")
        self.single("Connect Client to Journal with an arrow labeled 'Read and Write'.",
                    "CONNECT Client -> Journal : Read and Write",label="Read and Write")
        for tail in ("and label it high tide","and make that arrow say high tide",
                     "and caption the same connection as high tide"):
            text="Connect Client to Journal "+tail
            self.single(text,"CONNECT Client -> Journal : high tide",label="high tide")
            self.rejects(text,"CONNECT Client -> Journal")
            self.rejects(text,"CONNECT Client -> Journal : high")
        for text in ("Connect Client to Journal and make the arrow say high tide then clear the board",
                     "Connect Client to Journal and set another arrow to high tide",
                     "Connect Client to Journal and label the other edge as high tide",
                     "Do not connect Client to Journal and label it high tide"):
            self.rejects(text,"CONNECT Client -> Journal : high tide")

    def test_existing_directed_target_before_or_after_descriptive_words(self):
        self.board.apply(self.propose("Client feeds Journal","CONNECT Client -> Journal")[1])
        self.board.apply(self.propose("Journal feeds Client","CONNECT Journal -> Client")[1])
        for text in ("Change the caption on the long visible arrow from Client to Journal to round trip",
                     "Update the text on the Client to Journal connector to round trip",
                     "Label the Client to Journal arrow as round trip",
                     "Give the Client to Journal connector the caption round trip"):
            self.single(text,"RELABEL Client -> Journal : round trip",op="label",id="e1",value="round trip")
            self.rejects(text,"RELABEL Journal -> Client : round trip")
            self.rejects(text,"CONNECT Client -> Journal : round trip")
        for text in ("She said to label the arrow from Client to Journal as round trip",
                     "Do we already have a label on the arrow from Client to Journal saying round trip?",
                     "Is it true that the arrow from Client to Journal should read round trip?",
                     "I heard that the arrow from Client to Journal should read round trip.",
                     "Create an arrow from Client to Journal labeled round trip"):
            self.rejects(text,"RELABEL Client -> Journal : round trip")

    def test_complete_endpoints_even_if_longer_name_is_absent(self):
        self.rejects("Connect Client Archive to Journal","CONNECT Client -> Journal")
        self.rejects("Connect Client to Journal Archive","CONNECT Client -> Journal")
        self.rejects("Connect Client to Journal Archive labeled high tide",
                     "CONNECT Client -> Journal : high tide")
        self.rejects("Connect Client to Journal and decorate it", "CONNECT Client -> Journal")
        self.rejects("Connect Client to Journal / emphasize it", "CONNECT Client -> Journal")
        self.rejects("Connect Client to Journal. Make it glow", "CONNECT Client -> Journal")
        self.board.apply(self.propose("Draw a box named Journal Archive","BOX Journal Archive")[1])
        self.rejects("Connect Client to Journal Archive","CONNECT Client -> Journal")
        for name in ('Journal Archive','"Journal Archive"'):
            self.single(f"Connect Client to {name} labeled high tide", "CONNECT Client -> Journal Archive : high tide",
                        op="connect", **{"from":"n1","to":"n3"})

    def test_complete_names_and_residual_clauses(self):
        for text in ("Draw a box for Elm and flip it", "Draw an Elm box and annotate it",
                     "Sketch a rectangle named Elm but don't show it",
                     "Draw a box for Elm then round its corners"):
            self.rejects(text,"BOX Elm")
        self.rejects("Draw a box for Elm and flip it","BOX Elm and flip it")
        for text in ("Draw an Event Archive box","Draw a box for Event Archive"):
            self.rejects(text,"BOX Event")
            self.rejects(text,"BOX Archive")
            self.single(text,"BOX Event Archive",label="Event Archive")
        self.single('Draw a box labeled "Elm and Oak"',"BOX Elm and Oak",label="Elm and Oak")

    def test_finish_or_size_is_not_an_implicit_label(self):
        for name in ("Glossy", "Matte", "Transparent", "Shadowed", "Large", "Tiny"):
            self.rejects(f"Draw a {name} box once, please", "BOX "+name)
            self.single(f"Draw a box labeled {name}", "BOX "+name, label=name)

    def test_compact_component_boundaries(self):
        for name in ("Event Archive", "Object Storage", "Circuit Breaker", "Cedar Grove", "Harbor Signal"):
            article = "an" if name[0] in "EO" else "a"
            text = f"Draw {article} {name} box"
            self.single(text, "BOX "+name, label=name)
            for part in name.split():
                self.rejects(text, "BOX "+part)
            self.rejects(text+" in purple", "BOX "+name)
        for name in ("Transit", "Harbor", "Orchard"):
            article = "an" if name.startswith("O") else "a"
            text = f"Sketch {article} {name} rectangle once, please"
            self.single(text, "BOX "+name, label=name)
            self.rejects(text+" and clear it", "BOX "+name)
            self.rejects(text, "STACK "+name)

    def test_compact_premodifiers_cannot_absorb_instructions(self):
        for name in ("Blue", "Striped", "Small", "Four", "Move", "Stack",
                     "Blue Archive", "Dashed Red", "Four Nodes", "Event  Archive"):
            self.rejects(f"Draw a {name} box once, please", "BOX "+name)
        for text in ("Can you put a striped CPU rectangle on the canvas?",
                     "I'd love a little CPU rectangle. Never mind.",
                     "I'd love a little blue CPU rectangle.",
                     "Draw a neat CPU rectangle.", "Please draw a little CPU rectangle."):
            self.rejects(text,"BOX CPU")

    def test_quantity_witness_is_not_a_label_or_an_option(self):
        for quantity in ("a hundred","fifty","twenty one","four"):
            self.rejects(f"Create a stack of {quantity} boxes named Finch","STACK Finch")
        for text in ("Create a stack of three boxes named Finch","Create a stack named Finch",
                     "Create a stack of boxes named Finch"):
            self.single(text,"STACK Finch",label="Finch",instances=3)
        self.single("Draw a stack named Fifty","STACK Fifty",label="Fifty",instances=3)

    def test_complete_artifact_authority_and_quote_margins(self):
        for text in ("Create a report about an Elm box", "Have the team draw a box named Elm",
                     "Have we ever drawn a box for Elm?", "Could you give me a history of a box for Elm?",
                     'Draw "Elm" in a box this Friday', 'Draw a box labeled "Elm", add a shadow',
                     "Draw box Elm, give it a shadow", "Draw a box named Elm with a shadow",
                     "Draw a box named Elm later in the meeting"):
            self.rejects(text, "BOX Elm")
        self.rejects("Draw a box named Elm with a shadow","BOX Elm with a shadow")
        self.single('Draw a box called "Elm with a shadow"',"BOX Elm with a shadow",label="Elm with a shadow")
        for text in ("Create fifty layers for Finch", "Draw fifty stacked boxes named Finch",
                     "Draw a pile of fifty boxes named Finch",
                     "Draw three stack groups of boxes labeled Finch"):
            self.rejects(text,"STACK Finch")
        for text in ("Draw a pile of boxes named Finch","Could you create a stack named Finch?",
                     "Give Finch three layers","Create a stack of three boxes named Finch"):
            self.single(text,"STACK Finch",label="Finch",instances=3)

    def test_direct_path_and_dataflow_keep_distinct_argument_roles(self):
        for text in ("Give me an example arrow drawing from Client to Journal",
                     "Draw a scaffold for an arrow from Client to Journal",
                     "Sketch an arrow from Client feeds traffic to Journal",
                     "Client sends traffic via a service to Journal"):
            self.rejects(text,"CONNECT Client -> Journal")
        self.single("Client feeds Journal","CONNECT Client -> Journal",op="connect")
        self.single("Please draw a link starting at Client and finishing at Journal",
                    "CONNECT Client -> Journal",op="connect")
        self.single("Create a link from Client to Journal that reads receipts",
                    "CONNECT Client -> Journal : receipts",label="receipts")

    def test_quoted_caption_never_hides_attached_edit_or_schedule(self):
        for tail in (", add a shadow"," this Friday"," above the diagram",", annotate it"):
            self.rejects('Draw an arrow from Client to Journal labeled "high tide"'+tail,
                         "CONNECT Client -> Journal : high tide")
        self.rejects("Connect Client to Journal labeled high tide with shadow",
                     "CONNECT Client -> Journal : high tide with shadow")
        created="Connect Client to Journal with an arrow labeled 'Read and Write'."
        self.board.apply(self.propose(created,"CONNECT Client -> Journal : Read and Write")[1])
        self.single("Add the caption receipts to the arrow from Client to Journal",
                    "RELABEL Client -> Journal : receipts",op="label",id="e1",value="receipts")
        self.rejects('Change the caption on the arrow from Client to Journal to "incoming" this Friday',
                     "RELABEL Client -> Journal : incoming")

    def test_flow_valence_is_directional_and_question_safe(self):
        for text in ("Client sends data from Journal", "Client forwards messages from Journal",
                     "Client receives data to Journal", "Client streams logs to Journal?",
                     "A connector should run from Client to Journal?"):
            self.rejects(text,"CONNECT Client -> Journal")
            self.rejects(text,"CONNECT Journal -> Client")
        for text in ("Client sends data to Journal", "Client forwards messages towards Journal",
                     "Journal gets events emitted by Client", "Journal receives from Client",
                     "Could you run a connector from Client to Journal?",
                     "Sketch a connector from Client towards Journal"):
            self.single(text,"CONNECT Client -> Journal",op="connect",**{"from":"n1","to":"n2"})
            self.rejects(text,"CONNECT Journal -> Client")

    def test_fronted_caption_restores_exact_existing_edge(self):
        for text,reply in (("Client feeds Journal","CONNECT Client -> Journal"),
                           ("Journal feeds Client","CONNECT Journal -> Client")):
            self.board.apply(self.propose(text,reply)[1])
        for text in ('Put a label saying "handshake packets" on the arrow from Client to Journal',
                     'Set "handshake packets" as the label for the arrow from Client to Journal',
                     'Could you update the label on the arrow from Client to Journal to "handshake packets"?'):
            self.single(text,"RELABEL Client -> Journal : handshake packets",op="label",id="e1",value="handshake packets")
            self.rejects(text,"RELABEL Journal -> Client : handshake packets")
            self.rejects(text,"CONNECT Client -> Journal : handshake packets")
        self.rejects("The arrow from Client to Journal should say daily?",
                     "RELABEL Client -> Journal : daily")
        self.assertEqual({i:e["label"] for i,e in self.board.edges.items()},{"e1":"","e2":""})

    def test_unquoted_modifier_cannot_hide_behind_literal_mask(self):
        for text,reply in (("Draw a dashed box","BOX dashed"),
                           ("Draw a fifty-box stack","STACK fifty-box"),
                           ("Draw a box called Jet named Stream","BOX Jet named Stream"),
                           ("Draw a box called Jet full of circles","BOX Jet full of circles"),
                           ("Place an arrow from Client to Journal with the caption receipts labeled draft",
                            "CONNECT Client -> Journal : receipts labeled draft")):
            self.rejects(text,reply)
        self.single('Draw a "dashed" box',"BOX dashed",label="dashed")
        self.single("Draw a box named Dashed","BOX Dashed",label="Dashed")
        self.single('Draw a "fifty-box" stack',"STACK fifty-box",label="fifty-box",instances=3)
        self.single('Draw a box called "Jet named Stream"',"BOX Jet named Stream",label="Jet named Stream")
        self.single('Connect Client to Journal labeled "receipts labeled draft"',
                    "CONNECT Client -> Journal : receipts labeled draft",label="receipts labeled draft")

    def test_explicit_inline_names_do_not_share_style_or_count_slots(self):
        self.rejects("Draw a dashed red box","BOX dashed red")
        self.rejects("Sketch a four-node stack","STACK four-node")
        self.single('Draw a "dashed red" box',"BOX dashed red",label="dashed red")
        self.single('Draw a box named dashed red',"BOX dashed red",label="dashed red")
        self.single('Draw a three-card stack named Compute',"STACK Compute",label="Compute",instances=3)
        self.single("Draw a CPU labeled box","BOX CPU",label="CPU",instances=1)

    def test_complete_endpoint_roles_with_quoted_or_articled_arguments(self):
        self.single('Draw an arrow from the "Client" and ending at the "Journal"',
                    "CONNECT Client -> Journal",op="connect",**{"from":"n1","to":"n2"})
        self.single('Draw an arrow pointing at the "Journal" and starting at the "Client"',
                    "CONNECT Client -> Journal",op="connect",**{"from":"n1","to":"n2"})
        for text in ('Draw an arrow from the "Client" and from the "Journal"',
                     'Draw an arrow to the "Client" and to the "Journal"',
                     'Connect "Client" and to "Journal"'):
            self.rejects(text,"CONNECT Client -> Journal")
            self.rejects(text,"CONNECT Journal -> Client")

    def test_no_duplicate_append_for_existing_directed_arrow(self):
        self.board.apply(self.propose("Connect Client to Journal","CONNECT Client -> Journal")[1])
        self.rejects("Draw the same arrow from Client to Journal","CONNECT Client -> Journal")
        self.rejects("Connect Client to Journal","CONNECT Client -> Journal")
        self.rejects("Connect Client to Journal labeled replies","CONNECT Client -> Journal : replies")
        self.single("Connect Journal to Client","CONNECT Journal -> Client",op="connect",
                    **{"from":"n2","to":"n1"})
        self.single("Label the arrow from Client to Journal as retries","RELABEL Client -> Journal : retries",
                    op="label",id="e1",value="retries")

    def test_independent_missing_label_raises_one_typed_slot_without_a_guess(self):
        for text,prediction,kind in (
            ("Draw a box", "NONE", "box"),
            ("Could you draw a rectangle?", "BOX Guess", "box"),
            ("Create a stack of three boxes", "STACK Guess", "stack"),
            ("Draw a stacked box", "NONE", "stack"),
            ("Add a box named", "NONE", "box"),
        ):
            snapshot=self.board.snapshot()
            with self.subTest(text=text), self.assertRaises(MissingNodeLabel) as caught:
                self.propose(text,prediction)
            self.assertEqual(caught.exception.kind,kind)
            self.assertIn("Call it Relay",str(caught.exception))
            self.assertNotIn("Guess",str(caught.exception))
            self.assertEqual(self.board.snapshot(),snapshot)

    def test_readonly_fragments_and_unsupported_commands_never_open_a_slot(self):
        for text in (
            "Do we have a box?", 'She said “Draw a box”', "Draw a dashed box", "Make a small box",
            "Draw a stack of four boxes", "Draw a box and connect it to Client",
            "Draw something other than a box", "Draw the existing box", "Draw boxes",
            "Create a report about a box", "Draw a circle", "Connect Client to unknown",
            "Draw an Edge Archive box", "Draw a box Client overhead",
            "Draw a box on it", "Draw a box inside the box", "Show me a box",
        ):
            with self.subTest(text=text):
                try:
                    canonical,op=self.propose(text,"BOX Client")
                except MissingNodeLabel as err:
                    self.fail(f"Opened unexpected clarification for {text!r}: {err}")
                except Rejected:
                    continue
                self.assertIsNone(canonical)
                self.assertIsNone(op)
        self.single('Draw a box named "Client overhead"',"BOX Client overhead",label="Client overhead")

    def test_scoped_label_reply_requires_exact_new_text_and_same_shape(self):
        board_before=self.board.snapshot()
        for phrase,raw,shape,count in (
            ("Call it Relay","BOX Relay","box",1),
            ("Name it api gateway.","STACK API Gateway","stack",3),
            ('Label it "Look before leap"',"BOX Look before leap","box",1),
            ("Label: Fulfillment","STACK Fulfillment","stack",3),
        ):
            with self.subTest(phrase=phrase):
                self.assertTrue(is_label_reply(phrase))
                canonical,doc=compile_reply(phrase,json.dumps({"command":raw}),self.board,
                                            missing_label_kind=shape)
                self.assertIn(doc["ops"][0]["label"],phrase)
                self.assertEqual(doc["ops"][0]["instances"],count)
                self.assertEqual(self.board.snapshot(),board_before)
        for phrase,raw,shape in (
            ("Call it Relay","BOX Guess","box"), ("Call it Relay","STACK Relay","box"),
            ("Call it Relay","BOX Relay",None), ("Call it Relay","NONE","box"),
            ("yes","STACK Guess","stack"), ('"Relay"',"BOX Relay","box"),
            ("Call it Relay and erase it","BOX Relay","box"),
            ("Call it Relay. Paint it red","BOX Relay. Paint it red","box"),
            ("Draw a box","NONE","stack"),
        ):
            with self.subTest(phrase=phrase,shape=shape), self.assertRaises(Rejected) as caught:
                compile_reply(phrase,json.dumps({"command":raw}),self.board,missing_label_kind=shape)
            self.assertNotIsInstance(caught.exception,MissingNodeLabel)
            self.assertEqual(self.board.snapshot(),board_before)
        _,doc=compile_reply("Draw a box named Fresh",'{"command":"BOX Fresh"}',self.board,
                            missing_label_kind="stack")
        self.assertEqual((doc["ops"][0]["label"],doc["ops"][0]["instances"]),("Fresh",1))

    def test_scoped_label_delimiters_disallow_asr_compounds_and_timing(self):
        _,doc=compile_reply("Call it, Relay", '{"command":"BOX Relay"}', self.board,missing_label_kind="box")
        self.assertEqual(doc["ops"][0]["label"],"Relay")
        _,doc=compile_reply("Name it: Relay", '{"command":"STACK Relay"}', self.board,missing_label_kind="stack")
        self.assertEqual(doc["ops"][0]["instances"],3)
        for text,value in (('Name it "Relay tonight"', "Relay tonight"),
                           ("Call it quote API Gateway end quote", "API Gateway")):
            with self.subTest(text=text):
                _,doc=compile_reply(text,json.dumps({"command":"BOX "+value}),self.board,missing_label_kind="box")
                self.assertEqual(doc["ops"][0]["label"],value)
        for suffix in ("Relay draw another stack", "Relay name the box Press", "Relay right now",
                       "Relay tonight", "tonight", "now", "quote",
                       "quote Relay end quote draw another stack",
                       "quote Relay end quote quote Worker end quote",
                       "quote Relay end quote tonight"):
            for proposal in {"BOX Relay","BOX "+suffix}:
                with self.subTest(suffix=suffix,proposal=proposal),self.assertRaises(Rejected):
                    compile_reply("Name it "+suffix,json.dumps({"command":proposal}),self.board,
                                  missing_label_kind="box")
        _,doc=compile_reply("Draw a box named API Gateway",'{"command":"BOX API Gateway"}',self.board,
                            missing_label_kind="stack")
        self.assertEqual((doc["ops"][0]["label"],doc["ops"][0]["instances"]),("API Gateway",1))
        self.assertEqual((len(self.board.nodes),self.board.revision,len(self.board.history)),(2,2,2))

    def test_shared_literal_slot_does_not_consume_an_asr_command(self):
        for text,command in (
            ("Draw a box named Relay draw another stack","BOX Relay draw another stack"),
            ("Draw a box named Relay draw another stack","BOX Relay"),
            ("Draw a box named Relay name the box Press","BOX Relay name the box Press"),
            ("Draw a box named Relay flip it","BOX Relay flip it"),
            ("Draw a box named Relay tonight","BOX Relay tonight"),
            ("Connect Client to Journal with a caption Relayish draw another box",
             "CONNECT Client -> Journal : Relayish draw another box"),
            ("Connect Client to Journal with a caption Relayish draw another box",
             "CONNECT Client -> Journal : Relayish"),
        ):
            self.rejects(text,command)
        for text,command,name in (
            ('Draw a box named "Relay draw another stack"',"BOX Relay draw another stack","Relay draw another stack"),
            ('Draw a box called Read Cache',"BOX Read Cache","Read Cache"),
            ("Draw a box named API Gateway","BOX API Gateway","API Gateway"),
            ('Connect Client to Journal with a caption "Relayish draw another box"',
             "CONNECT Client -> Journal : Relayish draw another box","Relayish draw another box"),
            ("Connect Client to Journal labeled request traffic",
             "CONNECT Client -> Journal : request traffic","request traffic"),
            ("Connect Client to Journal with a caption message label tracker",
             "CONNECT Client -> Journal : message label tracker","message label tracker"),
        ):
            self.single(text,command,label=name)
        self.board.apply(self.propose("Connect Client to Journal","CONNECT Client -> Journal")[1])
        self.rejects("Set the caption on the arrow from Client to Journal to wait metrics draw a box",
                     "RELABEL Client -> Journal : wait metrics draw a box")
        self.single('Set the caption on the arrow from Client to Journal to "metrics draw a box"',
                    "RELABEL Client -> Journal : metrics draw a box",id="e1",value="metrics draw a box")
