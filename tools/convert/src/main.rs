use adblock::lists::{FilterSet,ParseOptions,RuleTypes};
use std::io::Read;
fn main(){let mut s=String::new();std::io::stdin().read_to_string(&mut s).unwrap();
 let mut fs=FilterSet::new(true);
 fs.add_filter_list(s,ParseOptions{rule_types:RuleTypes::All,..Default::default()});
 let (rules,used)=fs.into_content_blocking().unwrap();
 eprintln!("used {} rules {}",used.len(),rules.len());
 println!("{}",serde_json::json!({"rules":rules,"used":used}));}
